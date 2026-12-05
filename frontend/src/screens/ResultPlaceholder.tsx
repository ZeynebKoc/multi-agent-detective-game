import ErrorNotice from '../components/ErrorNotice'
import { useGameStore } from '../game/store'

export default function ResultPlaceholder() {
  const status = useGameStore((s) => s.status)
  const accusation = useGameStore((s) => s.lastAccusation)
  const pending = useGameStore((s) => s.pending)
  const error = useGameStore((s) => s.error)
  const newGame = useGameStore((s) => s.newGame)

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-4 p-6">
      <h1 className="text-2xl">{status === 'won' ? 'Vakayı çözdünüz.' : 'Vaka çözülemedi.'}</h1>
      {accusation && <p>{accusation.feedback}</p>}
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
