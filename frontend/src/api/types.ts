// Mirrors the response models in backend/app/api/sessions.py.

export type GameStatus = 'active' | 'won' | 'lost'

export interface CreateSessionResponse {
  session_id: string
  scenario_id: string
  time_limit_seconds: number
  remaining_seconds: number
}

export interface SessionState {
  started: boolean
  status: GameStatus
  remaining_seconds: number
  wrong_accusations: number
  hints_used: number
  hints_remaining: number
  hints: string[]
  penalty_seconds: number
  max_wrong_accusations: number
}

export interface VictimCard {
  name: string
  age: number
  occupation: string
  location: string
}

export interface PersonCard {
  character_id: string
  name: string
  occupation: string
  location: string
}

export interface CaseFile {
  title: string
  summary: string
  victim: VictimCard
  people: PersonCard[]
  starting_facts: string[]
}

export interface AskResponse {
  answer: string
  remaining_seconds: number
}

export interface HintResponse {
  hint: string
  hints_remaining: number
}

export interface AccuseResponse {
  correct: boolean
  feedback: string
  status: GameStatus
  remaining_seconds: number
  // Present only when this accusation ended the game.
  culprit_id?: string
}
