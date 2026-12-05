import ErrorNotice from '../components/ErrorNotice'
import { formatClock } from '../game/format'
import { useGameStore } from '../game/store'
import { useRemaining } from '../game/useRemaining'
import { useStateSync } from '../game/useStateSync'

export default function InterrogationPlaceholder() {
  useStateSync()
  const remaining = useRemaining()
  const error = useGameStore((s) => s.error)

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-4 p-6">
      <h1 className="text-2xl">Soruşturma</h1>
      <p>Kalan süre: {formatClock(remaining)}</p>
      <ErrorNotice code={error} />
    </main>
  )
}
