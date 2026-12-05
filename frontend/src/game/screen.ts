import type { GameStore } from './store'

export type Screen = 'loading' | 'start' | 'unavailable' | 'case-file' | 'interrogation' | 'result'

export function currentScreen(
  s: Pick<GameStore, 'restoring' | 'sessionId' | 'caseFile' | 'error' | 'status' | 'started'>,
): Screen {
  if (s.restoring) return 'loading'
  if (s.sessionId === null) return 'start'
  // A stored session is loaded synchronously; restore() has not run yet.
  if (s.caseFile === null) return s.error === null ? 'loading' : 'unavailable'
  if (s.status !== 'active') return 'result'
  if (s.started) return 'interrogation'
  return 'case-file'
}
