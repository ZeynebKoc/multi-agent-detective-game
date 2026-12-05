import { useEffect, useRef, useState } from 'react'

import type { PersonCard } from '../api/types'
import { MAX_REASONING_CHARS, charCount } from '../game/limits'
import { useGameStore } from '../game/store'
import AccuseDialog from './AccuseDialog'

type Props = {
  people: PersonCard[]
  timeUp: boolean
}

export default function AccusationBlock({ people, timeUp }: Props) {
  const pending = useGameStore((s) => s.pending)
  const active = useGameStore((s) => s.status === 'active')
  const [selectedId, setSelectedId] = useState('')
  const [reasoning, setReasoning] = useState('')
  const [confirming, setConfirming] = useState(false)
  const selectRef = useRef<HTMLSelectElement>(null)

  useEffect(() => {
    if (timeUp) selectRef.current?.focus()
  }, [timeUp])

  const selected = people.find((p) => p.character_id === selectedId) ?? null
  const count = charCount(reasoning.trim())
  const canAccuse = selected !== null && !pending && active && count <= MAX_REASONING_CHARS

  return (
    <section
      className={`flex shrink-0 flex-col gap-2 border-t bg-[rgb(176_85_46/0.07)] p-3 ${timeUp ? 'order-first border-b' : ''}`}
    >
      {timeUp && (
        <p role="status" className="border-l-[0.1875rem] border-danger pl-2 font-ui font-semibold">
          Süreniz doldu; son kararınızı verin.
        </p>
      )}
      <h2 className="section-title section-title-rule">Son karar</h2>
      <select
        ref={selectRef}
        className="field"
        aria-label="Suçlanacak kişi"
        value={selectedId}
        onChange={(e) => setSelectedId(e.target.value)}
      >
        <option value="">Kişi seçin</option>
        {people.map((p) => (
          <option key={p.character_id} value={p.character_id}>
            {p.name}
          </option>
        ))}
      </select>
      <textarea
        className="field h-20 resize-none"
        aria-label="Gerekçeniz"
        placeholder="Gerekçeniz"
        value={reasoning}
        onChange={(e) => setReasoning(e.target.value)}
      />
      <div className="flex items-center justify-between gap-2">
        <span className="font-ui text-xs text-muted">
          {count} / {MAX_REASONING_CHARS}
        </span>
        <button
          type="button"
          className="btn btn-danger"
          disabled={!canAccuse}
          onClick={() => setConfirming(true)}
        >
          <GavelIcon />
          Suçla
        </button>
      </div>
      {confirming && selected && (
        <AccuseDialog
          person={selected}
          reasoning={reasoning}
          timeUp={timeUp}
          onClose={() => setConfirming(false)}
        />
      )}
    </section>
  )
}

function GavelIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M14 4l6 6M11 7l6 6M12.5 5.5l-6 6M4 20l7-7" />
    </svg>
  )
}
