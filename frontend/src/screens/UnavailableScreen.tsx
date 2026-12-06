import ErrorNotice from '../components/ErrorNotice'
import { useGameStore } from '../game/store'

export default function UnavailableScreen() {
  const pending = useGameStore((s) => s.pending)
  const error = useGameStore((s) => s.error)
  const restore = useGameStore((s) => s.restore)
  const newGame = useGameStore((s) => s.newGame)

  return (
    <div className="desk min-h-dvh p-4 sm:p-6">
      <main className="paper mx-auto flex max-w-xl flex-col gap-4 p-6">
        <p>Oyununuz yüklenemedi.</p>
        <ErrorNotice code={error} />
        <div className="flex gap-2">
          <button
            type="button"
            className="btn btn-primary"
            disabled={pending}
            onClick={() => void restore()}
          >
            Yeniden dene
          </button>
          <button
            type="button"
            className="btn"
            disabled={pending}
            onClick={() => void newGame()}
          >
            Yeni oyun
          </button>
        </div>
      </main>
    </div>
  )
}
