import ErrorNotice from '../components/ErrorNotice'
import { useGameStore } from '../game/store'

export default function StartScreen() {
  const pending = useGameStore((s) => s.pending)
  const error = useGameStore((s) => s.error)
  const expired = useGameStore((s) => s.sessionExpired)
  const newGame = useGameStore((s) => s.newGame)

  return (
    <div className="desk min-h-dvh p-4 sm:p-6">
      <main className="paper mx-auto flex max-w-xl flex-col gap-4 p-6">
        <h1 className="font-display text-[1.875rem] font-bold italic">Alice Quill: Gece Postası</h1>
        <p>
          Süre, soruşturmayı başlattığınızda işlemeye başlar. O zamana kadar vaka dosyasını
          dilediğiniz kadar inceleyebilirsiniz.
        </p>
        <ErrorNotice code={error ?? (expired ? 'session_not_found' : null)} />
        <button
          type="button"
          className="btn btn-primary self-start"
          disabled={pending}
          onClick={() => void newGame()}
        >
          {pending ? 'Hazırlanıyor…' : 'Yeni oyun'}
        </button>
      </main>
    </div>
  )
}
