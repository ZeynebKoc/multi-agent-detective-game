import { useState } from 'react'

import type { PersonCard } from '../api/types'
import { initials } from '../game/format'
import { usePortrait } from '../game/portraits'
import { personTone } from '../game/tones'
import BoardStrings from './BoardStrings'
import Portrait from './Portrait'

type Props = {
  people: PersonCard[]
  activeId: string | null
  onInterrogate: (characterId: string) => void
}

const CORNERS = [
  'top-1.5 left-1.5',
  'top-1.5 right-1.5 -scale-x-100',
  'bottom-1.5 left-1.5 -scale-y-100',
  'right-1.5 bottom-1.5 -scale-100',
]

function Corner({ className }: { className: string }) {
  return (
    <svg
      viewBox="0 0 40 40"
      className={`board-corner hidden sm:block ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.3"
      aria-hidden="true"
    >
      <path d="M3 37V12a9 9 0 0 1 9-9h25" />
      <path d="M8 37V16a8 8 0 0 1 8-8h21" opacity=".5" />
      <path d="M3 3l7 7" opacity=".8" />
      <circle cx="12" cy="12" r="2" fill="currentColor" />
    </svg>
  )
}

function PaperFilters() {
  return (
    <svg className="absolute h-0 w-0" aria-hidden="true">
      <filter id="paper-rough">
        <feTurbulence type="fractalNoise" baseFrequency=".035" numOctaves="3" seed="4" result="t" />
        <feDisplacementMap in="SourceGraphic" in2="t" scale="7" />
      </filter>
      <filter id="photo-rough">
        <feTurbulence type="fractalNoise" baseFrequency=".05" numOctaves="2" seed="9" result="t" />
        <feDisplacementMap in="SourceGraphic" in2="t" scale="4" />
      </filter>
    </svg>
  )
}

function BoardPhoto({ person, index }: { person: PersonCard; index: number }) {
  const { src, onError } = usePortrait(person.character_id)
  return (
    <span
      className={`board-photo hidden min-h-0 flex-1 items-center justify-center font-display text-5xl text-[rgb(251_245_234/0.92)] sm:flex ${src ? 'board-photo-portrait' : ''}`}
      style={{ background: personTone(index) }}
      aria-hidden="true"
    >
      {src ? (
        <img src={src} alt="" aria-hidden="true" className="portrait-img" onError={onError} />
      ) : (
        initials(person.name)
      )}
    </span>
  )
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
    <>
      <PaperFilters />
      {CORNERS.map((position) => (
        <Corner key={position} className={position} />
      ))}

      <ul className="people-board">
        {people.map((p, index) => {
          const isFlipped = flipped.has(p.character_id)
          const isActive = p.character_id === activeId
          return (
            <li
              key={p.character_id}
              className={`board-card flex min-w-0 [overflow-wrap:anywhere] ${isActive ? 'board-card-active' : ''}`}
            >
              <span className="board-anchor" data-board-anchor aria-hidden="true" />
              {isActive && !isFlipped && (
                <span className="board-tag hidden sm:block">Konuşuluyor</span>
              )}

              <button
                type="button"
                className={`flex min-w-0 flex-1 items-center gap-3 p-3 text-left sm:flex-col sm:items-stretch sm:gap-0 sm:px-2 sm:pt-3 sm:pb-0 sm:text-center ${isFlipped ? 'invisible' : ''}`}
                onClick={() => toggle(p.character_id)}
              >
                <span className="sm:hidden">
                  <Portrait name={p.name} portraitId={p.character_id} tone={index} size="md" />
                </span>
                <BoardPhoto person={p} index={index} />
                <span className="flex min-w-0 flex-col sm:h-11 sm:shrink-0 sm:justify-center">
                  <span className="font-display sm:text-xl sm:italic">{p.name}</span>
                  <span className="font-ui text-[0.8125rem] text-muted sm:hidden">{p.occupation}</span>
                </span>
              </button>

              {isFlipped && (
                <div className="absolute inset-0 flex items-center gap-3 overflow-y-auto p-3 sm:flex-col sm:items-stretch sm:gap-1.5 sm:px-3 sm:pt-5">
                  <p className="hidden border-b pb-1 font-display text-[1.3125rem] italic sm:block">
                    {p.name}
                  </p>
                  <dl className="min-w-0 flex-1 text-[0.8125rem] sm:flex-none">
                    <div className="hidden sm:block">
                      <dt className="inline font-ui text-muted">Meslek: </dt>
                      <dd className="inline">{p.occupation}</dd>
                    </div>
                    <div>
                      <dt className="inline font-ui text-muted">Yer: </dt>
                      <dd className="inline">{p.location}</dd>
                    </div>
                  </dl>
                  <div className="flex shrink-0 flex-wrap gap-2 sm:mt-auto">
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      onClick={() => onInterrogate(p.character_id)}
                    >
                      Sorgula
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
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

      <BoardStrings count={people.length} />
    </>
  )
}
