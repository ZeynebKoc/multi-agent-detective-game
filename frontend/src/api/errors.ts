const SERVER_CODES = [
  'session_not_found',
  'character_not_found',
  'scenario_not_found',
  'not_started',
  'game_over',
  'time_up',
  'no_hints_left',
  'llm_error',
] as const

export type ServerErrorCode = (typeof SERVER_CODES)[number]
export type ErrorCode = ServerErrorCode | 'validation' | 'network' | 'timeout' | 'unknown'

export function isServerCode(value: unknown): value is ServerErrorCode {
  return typeof value === 'string' && (SERVER_CODES as readonly string[]).includes(value)
}

export class ApiError extends Error {
  readonly code: ErrorCode
  readonly status?: number

  constructor(code: ErrorCode, status?: number) {
    super(code)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}
