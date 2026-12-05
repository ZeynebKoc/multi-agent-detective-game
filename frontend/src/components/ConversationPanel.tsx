import { type KeyboardEvent, useEffect, useRef } from 'react'

import type { ErrorCode } from '../api/errors'
import type { PersonCard } from '../api/types'
import { MAX_QUESTION_CHARS, charCount } from '../game/limits'
import type { Exchange } from '../game/store'
import ErrorNotice from './ErrorNotice'
import Portrait from './Portrait'

type Props = {
  person: PersonCard
  tone: number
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
  tone,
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
      <header className="flex items-center gap-2.5 border-b p-3">
        <Portrait
          name={person.name}
          portraitId={person.character_id}
          tone={tone}
          size="md"
          ring="gold"
        />
        <div className="min-w-0 flex-1">
          <h2 className="section-title text-[1.3125rem]">{person.name}</h2>
          <p className="flex items-center gap-1.5 font-ui text-xs text-muted">
            <span className="h-[0.4375rem] w-[0.4375rem] rounded-full bg-gold" aria-hidden="true" />
            Konuşuluyor
          </p>
        </div>
        <button type="button" className="btn btn-sm" onClick={onClose}>
          Kapat
        </button>
      </header>

      <ol
        ref={listRef}
        className="flex flex-1 flex-col gap-3 p-3 [overflow-wrap:anywhere] lg:min-h-0 lg:overflow-y-auto"
      >
        {history.length === 0 && !waiting && <li className="text-muted">Henüz soru sormadınız.</li>}
        {history.map((exchange, i) => (
          <li key={i} className="flex flex-col gap-3">
            <p className="font-ui text-[#4a3626]">
              <span className="font-bold text-ink">Siz:</span> {exchange.question}
            </p>
            <div className="border-l-[0.1875rem] border-gold-d bg-card px-2.5 py-2 shadow-[0_1px_2px_rgb(40_20_5/0.15)]">
              <p className="font-display text-[0.9375rem] font-bold text-heading italic">
                {person.name}
              </p>
              <p>{exchange.answer}</p>
            </div>
          </li>
        ))}
        {waiting && <li className="text-muted italic">Yanıt bekleniyor…</li>}
      </ol>

      <form
        className="flex flex-col gap-2 border-t p-3"
        onSubmit={(e) => {
          e.preventDefault()
          if (canSend) onSend()
        }}
      >
        {timeUp && (
          <p className="border-l-[0.1875rem] border-danger pl-2 font-ui font-semibold">
            Süreniz doldu. Soru soramazsınız, ancak suçlamanızı yapabilirsiniz.
          </p>
        )}
        <ErrorNotice code={error} />
        <textarea
          rows={3}
          className="field resize-none"
          aria-label="Sorunuz"
          placeholder="Sorunuzu yazın…"
          value={draft}
          disabled={timeUp || waiting}
          onChange={(e) => onDraftChange(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <div className="flex items-center justify-between gap-2">
          <span className="font-ui text-xs text-muted">
            {count} / {MAX_QUESTION_CHARS}
          </span>
          <button type="submit" className="btn btn-primary" disabled={!canSend}>
            Gönder
          </button>
        </div>
      </form>
    </section>
  )
}
