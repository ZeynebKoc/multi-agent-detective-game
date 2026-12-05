import ErrorNotice from '../components/ErrorNotice'
import { useGameStore } from '../game/store'

export default function StartScreen() {
  const pending = useGameStore((s) => s.pending)
  const error = useGameStore((s) => s.error)
  const expired = useGameStore((s) => s.sessionExpired)
  const newGame = useGameStore((s) => s.newGame)

  return (
    <main className="mx-auto flex max-w-xl flex-col gap-4 p-6">
      <h1 className="text-2xl">Dedektif Oyunu</h1>
      <p>
        Süre, soruşturmayı başlattığınızda işlemeye başlar. O zamana kadar vaka dosyasını
        dilediğiniz kadar inceleyebilirsiniz.
      </p>
      <ErrorNotice code={error ?? (expired ? 'session_not_found' : null)} />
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
