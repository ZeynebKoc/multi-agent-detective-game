import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'

import * as api from '../api/client'
import { ApiError, type ErrorCode } from '../api/errors'
import type { CaseFile, GameStatus, SessionState } from '../api/types'
import { MAX_QUESTION_CHARS, MAX_REASONING_CHARS, charCount } from './limits'
import { type ClockAnchor, displayRemaining, nextAnchor } from './time'

export interface Exchange {
  question: string
  answer: string
}

export interface AccusationOutcome {
  characterId: string
  correct: boolean
  feedback: string
  // Only set once the game is over.
  culpritId?: string
}

// Kept in sessionStorage so a page refresh does not lose the game.
interface PersistedState {
  sessionId: string | null
  scenarioId: string | null
  timeLimitSeconds: number | null
  conversations: Record<string, Exchange[]>
  notes: string
  lastAccusation: AccusationOutcome | null
  activeCharacterId: string | null
}

interface ServerState {
  started: boolean
  status: GameStatus
  wrongAccusations: number
  hintsUsed: number
  hintsRemaining: number
  hints: string[]
  penaltySeconds: number
  maxWrongAccusations: number
  caseFile: CaseFile | null
  clock: ClockAnchor | null
}

interface RuntimeState {
  pending: boolean
  restoring: boolean
  error: ErrorCode | null
  // The stored session no longer exists on the server; back to the start screen.
  sessionExpired: boolean
}

interface Actions {
  newGame: () => Promise<boolean>
  start: () => Promise<boolean>
  ask: (characterId: string, question: string) => Promise<boolean>
  requestHint: () => Promise<boolean>
  accuse: (characterId: string, reasoning: string) => Promise<boolean>
  syncState: () => Promise<boolean>
  restore: () => Promise<boolean>
  setNotes: (notes: string) => void
  setActiveCharacter: (characterId: string | null) => void
  clearError: () => void
  reset: () => void
}

export type GameStore = PersistedState & ServerState & RuntimeState & Actions

const initialState: PersistedState & ServerState & RuntimeState = {
  sessionId: null,
  scenarioId: null,
  timeLimitSeconds: null,
  conversations: {},
  notes: '',
  lastAccusation: null,
  activeCharacterId: null,
  started: false,
  status: 'active',
  wrongAccusations: 0,
  hintsUsed: 0,
  hintsRemaining: 0,
  hints: [],
  penaltySeconds: 0,
  maxWrongAccusations: 0,
  caseFile: null,
  clock: null,
  pending: false,
  restoring: false,
  error: null,
  sessionExpired: false,
}

const codeOf = (err: unknown): ErrorCode => {
  if (err instanceof ApiError) return err.code
  console.error(err)
  return 'unknown'
}

export const isRunning = (s: Pick<GameStore, 'started' | 'status'>) =>
  s.started && s.status === 'active'

export const remainingSeconds = (s: GameStore, now = performance.now()) =>
  displayRemaining(s.clock, now, isRunning(s), s.timeLimitSeconds ?? 0)

// Bumped by every action that changes the game, so a periodic sync that was
// already on its way does not overwrite newer state.
let changes = 0

export const useGameStore = create<GameStore>()(
  persist(
    (set, get) => {
      const clockFor = (serverSeconds: number, stillRunning: boolean): ClockAnchor =>
        nextAnchor(get().clock, isRunning(get()), stillRunning, serverSeconds, performance.now())

      const fromServer = (s: SessionState): Partial<ServerState> => ({
        started: s.started,
        status: s.status,
        wrongAccusations: s.wrong_accusations,
        hintsUsed: s.hints_used,
        hintsRemaining: s.hints_remaining,
        hints: s.hints,
        penaltySeconds: s.penalty_seconds,
        maxWrongAccusations: s.max_wrong_accusations,
        clock: clockFor(s.remaining_seconds, s.started && s.status === 'active'),
      })

      const expire = () => {
        set({ ...initialState, sessionExpired: true, error: 'session_not_found' })
      }

      const refresh = async (id: string) => {
        set(fromServer(await api.getState(id)))
      }

      // One request at a time: while one is pending, other actions are ignored.
      const run = async (task: (id: string) => Promise<void>): Promise<boolean> => {
        const id = get().sessionId
        if (get().pending || id === null) return false
        changes += 1
        set({ pending: true, error: null })
        try {
          await task(id)
          return true
        } catch (err) {
          const code = codeOf(err)
          if (code === 'session_not_found') {
            expire()
            return false
          }
          if (code === 'time_up' || code === 'game_over' || code === 'not_started') {
            await refresh(id).catch(() => undefined)
          }
          set({ error: code })
          return false
        } finally {
          set({ pending: false })
        }
      }

      // Checks the server would make anyway, done locally to skip a request.
      const blocked = (): ErrorCode | null => {
        const s = get()
        if (!s.started) return 'not_started'
        if (s.status !== 'active') return 'game_over'
        if (remainingSeconds(s) <= 0) return 'time_up'
        return null
      }

      const refuse = (code: ErrorCode) => {
        set({ error: code })
        return false
      }

      return {
        ...initialState,

        newGame: async () => {
          if (get().pending) return false
          changes += 1
          set({ pending: true, error: null })
          try {
            const created = await api.createSession()
            const id = created.session_id
            const [state, caseFile] = await Promise.all([api.getState(id), api.getCaseFile(id)])
            set({
              ...initialState,
              sessionId: id,
              scenarioId: created.scenario_id,
              timeLimitSeconds: created.time_limit_seconds,
              caseFile,
              ...fromServer(state),
              // A new game never inherits the previous game's clock.
              clock: { remainingSeconds: state.remaining_seconds, receivedAt: performance.now() },
            })
            return true
          } catch (err) {
            set({ error: codeOf(err) })
            return false
          } finally {
            set({ pending: false })
          }
        },

        start: () =>
          run(async (id) => {
            set(fromServer(await api.startSession(id)))
          }),

        ask: async (characterId, question) => {
          if (get().pending) return false
          const text = question.trim()
          if (!text || charCount(text) > MAX_QUESTION_CHARS) return refuse('validation')
          const reason = blocked()
          if (reason) return refuse(reason)
          return run(async (id) => {
            const res = await api.askQuestion(id, characterId, text)
            const history = get().conversations[characterId] ?? []
            set({
              conversations: {
                ...get().conversations,
                [characterId]: [...history, { question: text, answer: res.answer }],
              },
              clock: clockFor(res.remaining_seconds, true),
            })
          })
        },

        requestHint: async () => {
          if (get().pending) return false
          const reason = blocked()
          if (reason) return refuse(reason)
          return run(async (id) => {
            const res = await api.requestHint(id)
            set({
              hints: [...get().hints, res.hint],
              hintsUsed: get().hintsUsed + 1,
              hintsRemaining: res.hints_remaining,
            })
            // The hint is already given; a failed refresh is fixed by the next sync.
            await refresh(id).catch(() => undefined)
          })
        },

        accuse: async (characterId, reasoning) => {
          if (get().pending) return false
          const text = reasoning.trim()
          if (charCount(text) > MAX_REASONING_CHARS) return refuse('validation')
          const s = get()
          if (!s.started) return refuse('not_started')
          if (s.status !== 'active') return refuse('game_over')
          return run(async (id) => {
            const res = await api.accuse(id, characterId, text)
            set({
              lastAccusation: {
                characterId,
                correct: res.correct,
                feedback: res.feedback,
                culpritId: res.culprit_id,
              },
              status: res.status,
              wrongAccusations: get().wrongAccusations + (res.correct ? 0 : 1),
              clock: clockFor(res.remaining_seconds, res.status === 'active'),
            })
            await refresh(id).catch(() => undefined)
          })
        },

        syncState: async () => {
          const id = get().sessionId
          if (get().pending || id === null) return false
          const before = changes
          try {
            const state = await api.getState(id)
            if (changes !== before || get().pending) return false
            set(fromServer(state))
            return true
          } catch (err) {
            // Periodic sync stays quiet unless the session is gone.
            if (codeOf(err) === 'session_not_found') expire()
            return false
          }
        },

        restore: async () => {
          const id = get().sessionId
          if (get().pending || id === null) return false
          changes += 1
          set({ pending: true, restoring: true, error: null })
          try {
            const [state, caseFile] = await Promise.all([api.getState(id), api.getCaseFile(id)])
            set({ caseFile, ...fromServer(state) })
            return true
          } catch (err) {
            const code = codeOf(err)
            if (code === 'session_not_found') expire()
            else set({ error: code })
            return false
          } finally {
            set({ pending: false, restoring: false })
          }
        },

        setNotes: (notes) => set({ notes }),

        setActiveCharacter: (activeCharacterId) => set({ activeCharacterId }),

        clearError: () => set({ error: null }),

        reset: () => {
          changes += 1
          set({ ...initialState })
        },
      }
    },
    {
      name: 'detective-game',
      version: 1,
      storage: createJSONStorage(() => sessionStorage),
      partialize: (s): PersistedState => ({
        sessionId: s.sessionId,
        scenarioId: s.scenarioId,
        timeLimitSeconds: s.timeLimitSeconds,
        conversations: s.conversations,
        notes: s.notes,
        lastAccusation: s.lastAccusation,
        activeCharacterId: s.activeCharacterId,
      }),
    },
  ),
)
