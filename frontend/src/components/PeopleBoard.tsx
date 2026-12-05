import { useState } from 'react'

import type { PersonCard } from '../api/types'
import { initials } from '../game/format'

export default function PeopleBoard({ people }: { people: PersonCard[] }) {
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
        return (
          <li
            key={p.character_id}
            className="relative flex min-w-0 overflow-hidden border [overflow-wrap:anywhere]"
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
                  <div>
                    <dt className="inline">Meslek: </dt>
                    <dd className="inline">{p.occupation}</dd>
                  </div>
                  <div>
                    <dt className="inline">Yer: </dt>
                    <dd className="inline">{p.location}</dd>
                  </div>
                </dl>
                <div className="shrink-0 sm:mt-auto">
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
