import type { ErrorCode } from '../api/errors'
import { errorMessage } from '../game/messages'

export default function ErrorNotice({ code }: { code: ErrorCode | null }) {
  if (code === null) return null
  return (
    <p role="alert" className="rounded border border-danger bg-card p-3 font-ui">
      {errorMessage(code)}
    </p>
  )
}
