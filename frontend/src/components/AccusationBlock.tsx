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
      className={`flex shrink-0 flex-col gap-2 border-t p-3 ${timeUp ? 'order-first border-b' : ''}`}
    >
      {timeUp && <p role="status">Süreniz doldu; son kararınızı verin.</p>}
      <h2 className="text-lg">Son karar</h2>
      <select
        ref={selectRef}
        className="border p-2"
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
        className="h-20 resize-none border p-2"
        aria-label="Gerekçeniz"
        placeholder="Gerekçeniz"
        value={reasoning}
        onChange={(e) => setReasoning(e.target.value)}
      />
      <div className="flex items-center justify-between gap-2">
        <span>
          {count} / {MAX_REASONING_CHARS}
        </span>
        <button
          type="button"
          className="border px-4 py-2"
          disabled={!canAccuse}
          onClick={() => setConfirming(true)}
        >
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
