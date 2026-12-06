import { formatClock } from '../game/format'

type Props = {
  title: string
  remaining: number
  timeLimit: number
  hintsRemaining: number
  hintsUsed: number
  onOpenHints: () => void
  onOpenCaseFile: () => void
}

const RING_RADIUS = 16
const RING_LENGTH = 2 * Math.PI * RING_RADIUS
const LAST_MINUTE = 60

function Clock({ remaining, timeLimit }: { remaining: number; timeLimit: number }) {
  const share = timeLimit > 0 ? Math.min(1, Math.max(0, remaining / timeLimit)) : 0
  const urgent = remaining <= LAST_MINUTE

  return (
    <div className="ml-auto flex items-center gap-2.5">
      <svg viewBox="0 0 40 40" className="h-10 w-10 -rotate-90" aria-hidden="true">
        <defs>
          <linearGradient id="clock-gold" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#f7e4a8" />
            <stop offset=".5" stopColor="#c9a35a" />
            <stop offset="1" stopColor="#8f6d2f" />
          </linearGradient>
        </defs>
        <circle cx="20" cy="20" r={RING_RADIUS} fill="none" stroke="#4a3324" strokeWidth="4" />
        {share > 0 && (
          <circle
            cx="20"
            cy="20"
            r={RING_RADIUS}
            fill="none"
            stroke={urgent ? 'var(--color-danger-on-dark)' : 'url(#clock-gold)'}
            strokeWidth="4"
            strokeDasharray={`${share * RING_LENGTH} ${RING_LENGTH}`}
            strokeLinecap="round"
          />
        )}
      </svg>
      <p className="flex flex-col leading-[1.05]">
        <span className="font-ui text-[0.625rem] tracking-[0.22em] text-band-muted">KALAN SÜRE</span>
        <span
          className={`font-display text-[1.75rem] [font-variant-numeric:tabular-nums_lining-nums] ${urgent ? 'text-danger-on-dark' : 'leaf'}`}
        >
          {formatClock(remaining)}
        </span>
      </p>
    </div>
  )
}

export default function TopBar({
  title,
  remaining,
  timeLimit,
  hintsRemaining,
  hintsUsed,
  onOpenHints,
  onOpenCaseFile,
}: Props) {
  return (
    <header className="top-band sticky top-0 z-10 flex flex-wrap items-center gap-x-5 gap-y-2 px-5 py-2">
      <div className="flex items-center gap-3">
        <span
          className="grid h-9 w-9 place-items-center rounded-full bg-[radial-gradient(circle_at_35%_30%,#4a3020,#1e1209)] shadow-[0_0_0_1px_var(--color-gold),0_0_0_0.1875rem_#241509,0_0_0_0.25rem_var(--color-gold-d)]"
          aria-hidden="true"
        >
          <svg
            viewBox="0 0 24 24"
            className="h-5 w-5 text-[#e2c27a]"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
          >
            <circle cx="10" cy="10" r="6" />
            <path d="M14.5 14.5l6 6" />
            <path d="M7.2 8.4a3.2 3.2 0 0 1 2.6-2" />
          </svg>
        </span>
        <div>
          <p className="font-ui text-[0.625rem] tracking-[0.3em] text-band-muted">VAKA</p>
          <h1 className="leaf font-display text-[1.875rem] leading-none font-bold italic">{title}</h1>
        </div>
      </div>

      <Clock remaining={remaining} timeLimit={timeLimit} />

      <button
        type="button"
        className="btn-band"
        aria-label={`İpucu, ${hintsRemaining} hak kaldı`}
        onClick={onOpenHints}
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.8.8 1 1.5 1 2.5h6c0-1 .2-1.7 1-2.5A6 6 0 0 0 12 3z" />
        </svg>
        İpucu
        <span className="flex gap-1" aria-hidden="true">
          {Array.from({ length: hintsRemaining + hintsUsed }, (_, i) => (
            <i
              key={i}
              className={`h-[0.5625rem] w-[0.5625rem] rounded-full ${
                i < hintsRemaining
                  ? 'bg-[radial-gradient(circle_at_35%_35%,#f7e4a8,#c9a35a_55%,#6e5122)]'
                  : 'shadow-[inset_0_0_0_1px_var(--color-gold)]'
              }`}
            />
          ))}
        </span>
      </button>
      <button type="button" className="btn-band" onClick={onOpenCaseFile}>
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
        </svg>
        Vaka Dosyası
      </button>
    </header>
  )
}
