import { initials } from '../game/format'
import { usePortrait } from '../game/portraits'
import { VICTIM_TONE, personTone } from '../game/tones'

type Props = {
  name: string
  portraitId: string
  tone: number | 'victim'
  size?: 'sm' | 'md'
  ring?: 'line' | 'gold'
}

export default function Portrait({ name, portraitId, tone, size = 'sm', ring = 'line' }: Props) {
  const { src, onError } = usePortrait(portraitId)
  const background = tone === 'victim' ? VICTIM_TONE : personTone(tone)
  const sizeClass = size === 'sm' ? 'h-8 w-8 text-[0.8125rem]' : 'h-[2.625rem] w-[2.625rem] text-[0.9375rem]'
  const ringClass =
    ring === 'gold'
      ? 'shadow-[0_0_0_0.125rem_var(--color-card),0_0_0_0.1875rem_var(--color-gold)]'
      : 'shadow-[0_0_0_0.125rem_var(--color-card),0_0_0_0.1875rem_var(--color-line)]'

  return (
    <span
      className={`flex shrink-0 items-center justify-center overflow-hidden rounded-full font-display text-[#fbf5ea] ${sizeClass} ${ringClass}`}
      style={{ background }}
      aria-hidden="true"
    >
      {src ? (
        <img src={src} alt="" aria-hidden="true" className="portrait-img" onError={onError} />
      ) : (
        initials(name)
      )}
    </span>
  )
}
