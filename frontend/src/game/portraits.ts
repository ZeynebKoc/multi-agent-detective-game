import { useState } from 'react'

import { useGameStore } from './store'

export function portraitUrl(scenarioId: string, portraitId: string): string {
  return `${import.meta.env.BASE_URL}portraits/${encodeURIComponent(scenarioId)}/${encodeURIComponent(portraitId)}.webp`
}

// The portrait's URL, or null when there is no scenario or the image failed to load.
export function usePortrait(portraitId: string): { src: string | null; onError: () => void } {
  const scenarioId = useGameStore((s) => s.scenarioId)
  const [failed, setFailed] = useState<string | null>(null)
  const url = scenarioId ? portraitUrl(scenarioId, portraitId) : null
  return { src: url !== failed ? url : null, onError: () => setFailed(url) }
}
