import { useState } from 'react'

import type { ErrorCode } from '../api/errors'
import type { PersonCard } from '../api/types'
import { formatDuration } from '../game/format'
import { useGameStore } from '../game/store'
import ErrorNotice from './ErrorNotice'
import Modal from './Modal'

type Props = {
  person: PersonCard
  reasoning: string
  timeUp: boolean
  onClose: () => void
}

export default function AccuseDialog({ person, reasoning, timeUp, onClose }: Props) {
  const wrong = useGameStore((s) => s.wrongAccusations)
  const max = useGameStore((s) => s.maxWrongAccusations)
  const penalty = useGameStore((s) => s.penaltySeconds)
  const feedback = useGameStore((s) => s.lastAccusation?.feedback ?? '')
  const pending = useGameStore((s) => s.pending)
  const accuse = useGameStore((s) => s.accuse)
  const [phase, setPhase] = useState<'confirm' | 'wrong'>('confirm')
  const [error, setError] = useState<ErrorCode | null>(null)

  const [ruleText] = useState(() => {
    const left = max - wrong - 1
    if (timeUp) return 'Süreniz doldu; bu suçlama oyunu bitirir.'
    if (left <= 0) return 'Bu suçlama yanlışsa oyun sona erer.'
    if (penalty > 0) {
      return `Suçlama yanlışsa sürenizden ${formatDuration(penalty)} düşer; ${left} hakkınız kalır.`
    }
    return `Suçlama yanlışsa ${left} hakkınız kalır.`
  })

  const confirm = async () => {
    setError(null)
    if (!(await accuse(person.character_id, reasoning))) {
      setError(useGameStore.getState().error)
      return
    }
    // A finished game switches to the result screen on its own.
    if (useGameStore.getState().status === 'active') setPhase('wrong')
  }

  return (
    <Modal
      label="Suçlama"
      onClose={onClose}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md overflow-y-auto border p-4"
    >
      {phase === 'confirm' ? (
        <div className="flex flex-col gap-3">
          <h2 className="text-xl">{person.name} suçlansın mı?</h2>
          <p>{ruleText}</p>
          <ErrorNotice code={error} />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="border px-4 py-2"
              disabled={pending}
              onClick={() => void confirm()}
            >
              {pending ? 'Suçlanıyor…' : 'Suçla'}
            </button>
            <button type="button" className="border px-4 py-2" disabled={pending} onClick={onClose}>
              Vazgeç
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <h2 className="text-xl">Suçlamanız yanlış.</h2>
          <p className="whitespace-pre-line">{feedback}</p>
          {penalty > 0 && <p>Sürenizden {formatDuration(penalty)} düştü.</p>}
          <button type="button" className="self-start border px-4 py-2" onClick={onClose}>
            Kapat
          </button>
        </div>
      )}
    </Modal>
  )
}
