import { formatClock } from '../game/format'

type Props = {
  title: string
  remaining: number
  hintsRemaining: number
  onOpenHints: () => void
  onOpenCaseFile: () => void
}

export default function TopBar({
  title,
  remaining,
  hintsRemaining,
  onOpenHints,
  onOpenCaseFile,
}: Props) {
  return (
    <header className="sticky top-0 z-10 flex flex-wrap items-center gap-x-4 gap-y-2 border-b bg-white p-3">
      <h1 className="text-xl">{title}</h1>
      <p className="ml-auto">Kalan süre: {formatClock(remaining)}</p>
      <button type="button" className="border px-3 py-1" onClick={onOpenHints}>
        İpucu ({hintsRemaining})
      </button>
      <button type="button" className="border px-3 py-1" onClick={onOpenCaseFile}>
        Vaka Dosyası
      </button>
    </header>
  )
}
