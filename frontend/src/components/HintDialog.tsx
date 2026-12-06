import { useState } from 'react'

import type { ErrorCode } from '../api/errors'
import { useGameStore } from '../game/store'
import ErrorNotice from './ErrorNotice'
import Modal from './Modal'

type Props = {
  timeUp: boolean
  onClose: () => void
}

export default function HintDialog({ timeUp, onClose }: Props) {
  const hints = useGameStore((s) => s.hints)
  const hintsRemaining = useGameStore((s) => s.hintsRemaining)
  const pending = useGameStore((s) => s.pending)
  const requestHint = useGameStore((s) => s.requestHint)
  const [error, setError] = useState<ErrorCode | null>(null)

  const lockReason =
    hintsRemaining <= 0
      ? 'Tüm ipuçlarını kullandınız.'
      : timeUp
        ? 'Süreniz doldu; ipucu alamazsınız.'
        : null

  const take = async () => {
    setError(null)
    if (!(await requestHint())) setError(useGameStore.getState().error)
  }

  return (
    <Modal label="İpuçları" onClose={onClose} className="paper m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md overflow-y-auto p-4">
      <div className="flex flex-col gap-3">
        <header className="flex items-center justify-between gap-4">
          <h2 className="section-title">İpuçları</h2>
          <button type="button" className="btn btn-sm" onClick={onClose}>
            Kapat
          </button>
        </header>
        {hints.length === 0 ? (
          <p className="text-muted">Henüz ipucu almadınız.</p>
        ) : (
          <ol className="flex list-decimal flex-col gap-1 pl-6">
            {hints.map((hint) => (
              <li key={hint}>{hint}</li>
            ))}
          </ol>
        )}
        <ErrorNotice code={error} />
        <button
          type="button"
          className="btn btn-primary self-start"
          disabled={pending || lockReason !== null}
          onClick={() => void take()}
        >
          {pending ? 'İpucu alınıyor…' : 'Yeni ipucu al'}
        </button>
        {lockReason && <p className="font-ui text-muted">{lockReason}</p>}
      </div>
    </Modal>
  )
}
