import type { ErrorCode } from '../api/errors'
import { errorMessage } from '../game/messages'

export default function ErrorNotice({ code }: { code: ErrorCode | null }) {
  if (code === null) return null
  return (
    <p role="alert" className="border p-3">
      {errorMessage(code)}
    </p>
  )
}
