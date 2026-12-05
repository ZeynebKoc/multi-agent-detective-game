import { useState } from 'react'

import type { PersonCard } from '../api/types'
import { initials } from '../game/format'

type Props = {
  people: PersonCard[]
  activeId: string | null
  onInterrogate: (characterId: string) => void
}

export default function PeopleBoard({ people, activeId, onInterrogate }: Props) {
  const [flipped, setFlipped] = useState<ReadonlySet<string>>(new Set())

  const toggle = (id: string) => {
    setFlipped((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  return (
    <ul className="people-board">
      {people.map((p) => {
        const isFlipped = flipped.has(p.character_id)
        const highlight = p.character_id === activeId ? 'outline-3 -outline-offset-3' : ''
        return (
          <li
            key={p.character_id}
            className={`relative flex min-w-0 overflow-hidden border [overflow-wrap:anywhere] ${highlight}`}
          >
            <button
              type="button"
              className={`flex min-w-0 flex-1 items-center gap-3 p-3 text-left sm:flex-col sm:justify-center sm:gap-2 sm:text-center ${isFlipped ? 'invisible' : ''}`}
              onClick={() => toggle(p.character_id)}
            >
              <span
                className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full border sm:rounded-none"
                aria-hidden="true"
              >
                {initials(p.name)}
              </span>
              <span className="flex min-w-0 flex-col">
                <span>{p.name}</span>
                <span className="sm:hidden">{p.occupation}</span>
              </span>
            </button>

            {isFlipped && (
              <div className="absolute inset-0 flex items-center gap-3 overflow-y-auto p-3 sm:flex-col sm:items-stretch sm:gap-2">
                <p className="hidden sm:block">{p.name}</p>
                <dl className="min-w-0 flex-1 sm:flex-none">
                  <div className="hidden sm:block">
                    <dt className="inline">Meslek: </dt>
                    <dd className="inline">{p.occupation}</dd>
                  </div>
                  <div>
                    <dt className="inline">Yer: </dt>
                    <dd className="inline">{p.location}</dd>
                  </div>
                </dl>
                <div className="flex shrink-0 flex-wrap gap-2 sm:mt-auto">
                  <button
                    type="button"
                    className="border px-3 py-1"
                    onClick={() => onInterrogate(p.character_id)}
                  >
                    Sorgula
                  </button>
                  <button
                    type="button"
                    className="border px-3 py-1"
                    onClick={() => toggle(p.character_id)}
                  >
                    Çevir
                  </button>
                </div>
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
}
