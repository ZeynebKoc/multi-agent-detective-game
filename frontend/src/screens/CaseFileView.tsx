import { useState } from 'react'

import type { CaseFile } from '../api/types'
import ErrorNotice from '../components/ErrorNotice'
import Portrait from '../components/Portrait'
import { useGameStore } from '../game/store'

const PAGES = ['Özet', 'Kurban', 'Kişiler', 'Başlangıç Olguları'] as const

type Props =
  | { mode: 'intro'; caseFile: CaseFile }
  | { mode: 'read'; caseFile: CaseFile; onClose: () => void }

type CardProps = {
  name: string
  portraitId: string
  tone: number | 'victim'
  lines: [string, string][]
}

function Card({ name, portraitId, tone, lines }: CardProps) {
  return (
    <div className="flex gap-3 rounded border bg-card p-3">
      <Portrait name={name} portraitId={portraitId} tone={tone} size="md" />
      <div>
        <p className="font-display text-[1.0625rem] font-bold italic">{name}</p>
        <dl className="text-[0.8125rem]">
          {lines.map(([label, value]) => (
            <div key={label} className="flex gap-1">
              <dt className="font-ui text-muted">{label}:</dt>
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
    <div className="flex flex-col gap-4">
      <header className="flex items-center justify-between gap-4">
        <h1 className="font-display text-2xl font-bold italic">Vaka Dosyası</h1>
        {props.mode === 'read' && (
          <button type="button" className="btn" onClick={props.onClose}>
            Kapat
          </button>
        )}
      </header>

      <section className="flex flex-col gap-3 border-y py-4">
        <h2 className="section-title section-title-rule">{PAGES[page]}</h2>

        {page === 0 && <p>{caseFile.summary}</p>}

        {page === 1 && (
          <Card
            name={caseFile.victim.name}
            portraitId="victim"
            tone="victim"
            lines={[
              ['Yaş', String(caseFile.victim.age)],
              ['Meslek', caseFile.victim.occupation],
              ['Yer', caseFile.victim.location],
            ]}
          />
        )}

        {page === 2 && (
          <div className="grid gap-3 sm:grid-cols-2">
            {caseFile.people.map((p, index) => (
              <Card
                key={p.character_id}
                name={p.name}
                portraitId={p.character_id}
                tone={index}
                lines={[
                  ['Meslek', p.occupation],
                  ['Yer', p.location],
                ]}
              />
            ))}
          </div>
        )}

        {page === 3 && (
          <ol className="flex list-decimal flex-col gap-1 pl-6">
            {caseFile.starting_facts.map((fact) => (
              <li key={fact}>{fact}</li>
            ))}
          </ol>
        )}
      </section>

      <nav className="flex items-center justify-between gap-4">
        <button
          type="button"
          className="btn"
          disabled={page === 0}
          onClick={() => setPage(page - 1)}
        >
          Geri
        </button>
        <span className="font-ui text-xs text-muted">
          Sayfa {page + 1} / {PAGES.length}
        </span>
        <button
          type="button"
          className="btn"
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
            className="btn btn-primary self-start"
            disabled={pending}
            onClick={() => void start()}
          >
            {pending ? 'Başlatılıyor…' : 'Soruşturmayı başlat'}
          </button>
        </div>
      )}
    </div>
  )
}
