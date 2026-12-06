import { ApiError, isServerCode } from './errors'
import type {
  AccuseResponse,
  AskResponse,
  CaseFile,
  CreateSessionResponse,
  HintResponse,
  SessionState,
} from './types'

const BASE = '/api/sessions'

// The server may take up to 60 s on a slow LLM call; give it some room.
export const REQUEST_TIMEOUT_MS = 90_000

async function readJson(res: Response): Promise<unknown> {
  const text = await res.text()
  if (!text) return undefined
  try {
    return JSON.parse(text)
  } catch {
    return undefined
  }
}

function toApiError(status: number, data: unknown): ApiError {
  if (status === 422) return new ApiError('validation', status)
  if (data !== null && typeof data === 'object' && 'detail' in data && isServerCode(data.detail)) {
    return new ApiError(data.detail, status)
  }
  // A 5xx without a JSON body comes from the dev proxy when the backend is down.
  if (status >= 500 && data === undefined) return new ApiError('network', status)
  return new ApiError('unknown', status)
}

async function request<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  try {
    const res = await fetch(BASE + path, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    })
    const data = await readJson(res)
    if (!res.ok) throw toApiError(res.status, data)
    if (data === undefined) throw new ApiError('unknown', res.status)
    return data as T
  } catch (err) {
    if (err instanceof ApiError) throw err
    throw new ApiError(controller.signal.aborted ? 'timeout' : 'network')
  } finally {
    clearTimeout(timer)
  }
}

const session = (id: string, action = '') =>
  `/${encodeURIComponent(id)}` + (action ? `/${action}` : '')

export const createSession = () => request<CreateSessionResponse>('POST', '')

export const startSession = (id: string) => request<SessionState>('POST', session(id, 'start'))

export const getState = (id: string) => request<SessionState>('GET', session(id))

export const getCaseFile = (id: string) => request<CaseFile>('GET', session(id, 'case-file'))

export const askQuestion = (id: string, characterId: string, question: string) =>
  request<AskResponse>('POST', session(id, 'ask'), { character_id: characterId, question })

export const requestHint = (id: string) => request<HintResponse>('POST', session(id, 'hint'))

export const accuse = (id: string, characterId: string, reasoning: string) =>
  request<AccuseResponse>('POST', session(id, 'accuse'), { character_id: characterId, reasoning })
