import type { CaseFile } from '../api/types'
import ErrorNotice from '../components/ErrorNotice'
import { formatClock } from '../game/format'
import { remainingSeconds, useGameStore } from '../game/store'

export default function ResultScreen({ caseFile }: { caseFile: CaseFile }) {
  const status = useGameStore((s) => s.status)
  const accusation = useGameStore((s) => s.lastAccusation)
  const wrongAccusations = useGameStore((s) => s.wrongAccusations)
  const remaining = useGameStore((s) => remainingSeconds(s))
  const pending = useGameStore((s) => s.pending)
  const error = useGameStore((s) => s.error)
  const newGame = useGameStore((s) => s.newGame)

  const culprit = caseFile.people.find((p) => p.character_id === accusation?.culpritId)

  return (
    <main className="mx-auto flex h-dvh max-w-2xl flex-col gap-4 p-6">
      <h1 className="text-2xl">{status === 'won' ? 'Vakayı çözdünüz.' : 'Vaka çözülemedi.'}</h1>
      <dl className="flex flex-col gap-1">
        {culprit && (
          <div>
            <dt className="inline">Fail: </dt>
            <dd className="inline">{culprit.name}</dd>
          </div>
        )}
        <div>
          <dt className="inline">Yanlış suçlama: </dt>
          <dd className="inline">{wrongAccusations}</dd>
        </div>
        <div>
          <dt className="inline">Kalan süre: </dt>
          <dd className="inline">{formatClock(remaining)}</dd>
        </div>
      </dl>
      {accusation && (
        <section className="flex min-h-0 flex-1 flex-col gap-2">
          <h2 className="text-lg">Değerlendirme</h2>
          <div className="min-h-0 flex-1 overflow-y-auto border p-3">
            <p className="whitespace-pre-line">{accusation.feedback}</p>
          </div>
        </section>
      )}
      <ErrorNotice code={error} />
      <button
        type="button"
        className="self-start border px-4 py-2"
        disabled={pending}
        onClick={() => void newGame()}
      >
        {pending ? 'Hazırlanıyor…' : 'Yeni oyun'}
      </button>
    </main>
  )
}
