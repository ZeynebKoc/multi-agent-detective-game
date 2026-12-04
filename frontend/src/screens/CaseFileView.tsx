import { useState } from 'react'

import type { CaseFile } from '../api/types'
import ErrorNotice from '../components/ErrorNotice'
import { initials } from '../game/format'
import { useGameStore } from '../game/store'

const PAGES = ['Özet', 'Kurban', 'Kişiler', 'Başlangıç Olguları'] as const

type Props =
  | { mode: 'intro'; caseFile: CaseFile }
  | { mode: 'read'; caseFile: CaseFile; onClose: () => void }

function Card({ name, lines }: { name: string; lines: [string, string][] }) {
  return (
    <div className="flex gap-3 border p-3">
      <div className="flex h-12 w-12 shrink-0 items-center justify-center border" aria-hidden="true">
        {initials(name)}
      </div>
      <div>
        <p>{name}</p>
        <dl>
          {lines.map(([label, value]) => (
            <div key={label} className="flex gap-1">
              <dt>{label}:</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  )
}

export default function CaseFileView(props: Props) {
  const { caseFile } = props
  const [page, setPage] = useState(0)
  const pending = useGameStore((s) => s.pending)
  const error = useGameStore((s) => s.error)
  const start = useGameStore((s) => s.start)
  const last = PAGES.length - 1

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-4 p-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl">Vaka Dosyası</h1>
        {props.mode === 'read' && (
          <button type="button" className="border px-4 py-2" onClick={props.onClose}>
            Kapat
          </button>
        )}
      </header>

      <section className="flex flex-col gap-3 border p-4">
        <h2 className="text-xl">{PAGES[page]}</h2>

        {page === 0 && <p>{caseFile.summary}</p>}

        {page === 1 && (
          <Card
            name={caseFile.victim.name}
            lines={[
              ['Yaş', String(caseFile.victim.age)],
              ['Meslek', caseFile.victim.occupation],
              ['Yer', caseFile.victim.location],
            ]}
          />
        )}

        {page === 2 && (
          <div className="grid gap-3 sm:grid-cols-2">
            {caseFile.people.map((p) => (
              <Card
                key={p.character_id}
                name={p.name}
                lines={[
                  ['Meslek', p.occupation],
                  ['Yer', p.location],
                ]}
              />
            ))}
          </div>
        )}

        {page === 3 && (
          <ol className="list-decimal pl-6">
            {caseFile.starting_facts.map((fact) => (
              <li key={fact}>{fact}</li>
            ))}
          </ol>
        )}
      </section>

      <nav className="flex items-center justify-between gap-4">
        <button
          type="button"
          className="border px-4 py-2"
          disabled={page === 0}
          onClick={() => setPage(page - 1)}
        >
          Geri
        </button>
        <span>
          Sayfa {page + 1} / {PAGES.length}
        </span>
        <button
          type="button"
          className="border px-4 py-2"
          disabled={page === last}
          onClick={() => setPage(page + 1)}
        >
          İleri
        </button>
      </nav>

      {props.mode === 'intro' && page === last && (
        <div className="flex flex-col gap-3">
          <ErrorNotice code={error} />
          <button
            type="button"
            className="self-start border px-4 py-2"
            disabled={pending}
            onClick={() => void start()}
          >
            {pending ? 'Başlatılıyor…' : 'Soruşturmayı başlat'}
          </button>
        </div>
      )}
    </main>
  )
}
