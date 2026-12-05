import { initials } from '../game/format'

const TONES = ['#7a5a3c', '#5c4a3a', '#8a6440', '#4f3f33']
const VICTIM_TONE = '#3b2a1e'

type Props = {
  name: string
  tone: number | 'victim'
  size?: 'sm' | 'md'
  ring?: 'line' | 'gold'
}

export default function Initials({ name, tone, size = 'sm', ring = 'line' }: Props) {
  const background = tone === 'victim' ? VICTIM_TONE : TONES[tone % TONES.length]
  const sizeClass = size === 'sm' ? 'h-8 w-8 text-[0.8125rem]' : 'h-[2.625rem] w-[2.625rem] text-[0.9375rem]'
  const ringClass =
    ring === 'gold'
      ? 'shadow-[0_0_0_0.125rem_var(--color-card),0_0_0_0.1875rem_var(--color-gold)]'
      : 'shadow-[0_0_0_0.125rem_var(--color-card),0_0_0_0.1875rem_var(--color-line)]'

  return (
    <span
      className={`flex shrink-0 items-center justify-center rounded-full font-display text-[#fbf5ea] ${sizeClass} ${ringClass}`}
      style={{ background }}
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  )
}
