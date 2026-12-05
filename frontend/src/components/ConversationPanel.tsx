import { type KeyboardEvent, useEffect, useRef } from 'react'

import type { ErrorCode } from '../api/errors'
import type { PersonCard } from '../api/types'
import { MAX_QUESTION_CHARS, charCount } from '../game/limits'
import type { Exchange } from '../game/store'
import ErrorNotice from './ErrorNotice'

type Props = {
  person: PersonCard
  history: Exchange[]
  draft: string
  onDraftChange: (text: string) => void
  onSend: () => void
  onClose: () => void
  waiting: boolean
  locked: boolean
  timeUp: boolean
  error: ErrorCode | null
}

export default function ConversationPanel({
  person,
  history,
  draft,
  onDraftChange,
  onSend,
  onClose,
  waiting,
  locked,
  timeUp,
  error,
}: Props) {
  const listRef = useRef<HTMLOListElement>(null)
  const text = draft.trim()
  const count = charCount(text)
  const canSend = !locked && !timeUp && text.length > 0 && count <= MAX_QUESTION_CHARS

  useEffect(() => {
    const list = listRef.current
    if (list) list.scrollTop = list.scrollHeight
  }, [history.length, waiting])

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return
    e.preventDefault()
    if (canSend) onSend()
  }

  return (
    <section className="flex flex-1 flex-col lg:min-h-0">
      <header className="flex items-start justify-between gap-2 border-b p-3">
        <div>
          <h2 className="text-lg">{person.name} ile konuşma</h2>
          <p>Konuşuluyor</p>
        </div>
        <button type="button" className="border px-3 py-1" onClick={onClose}>
          Kapat
        </button>
      </header>

      <ol ref={listRef} className="flex flex-1 flex-col gap-3 p-3 lg:min-h-0 lg:overflow-y-auto">
        {history.length === 0 && !waiting && <li>Henüz soru sormadınız.</li>}
        {history.map((exchange, i) => (
          <li key={i} className="flex flex-col gap-1">
            <p>
              <span>Siz:</span> {exchange.question}
            </p>
            <p>
              <span>{person.name}:</span> {exchange.answer}
            </p>
          </li>
        ))}
        {waiting && <li>Yanıt bekleniyor…</li>}
      </ol>

      <form
        className="flex flex-col gap-2 border-t p-3"
        onSubmit={(e) => {
          e.preventDefault()
          if (canSend) onSend()
        }}
      >
        {timeUp && <p>Süreniz doldu. Soru soramazsınız, ancak suçlamanızı yapabilirsiniz.</p>}
        <ErrorNotice code={error} />
        <textarea
          rows={3}
          className="resize-none border p-2"
          aria-label="Sorunuz"
          placeholder="Sorunuzu yazın…"
          value={draft}
          disabled={timeUp || waiting}
          onChange={(e) => onDraftChange(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <div className="flex items-center justify-between gap-2">
          <span>
            {count} / {MAX_QUESTION_CHARS}
          </span>
          <button type="submit" className="border px-4 py-2" disabled={!canSend}>
            Gönder
          </button>
        </div>
      </form>
    </section>
  )
}
