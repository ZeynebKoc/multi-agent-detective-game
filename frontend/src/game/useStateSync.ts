import { useEffect } from 'react'

import { isRunning, useGameStore } from './store'

export const SYNC_INTERVAL_MS = 30_000

// Re-reads the game state every 30 s and when the tab becomes visible again.
export function useStateSync(): void {
  const active = useGameStore((s) => s.sessionId !== null && isRunning(s))

  useEffect(() => {
    if (!active) return
    const sync = () => {
      void useGameStore.getState().syncState()
    }
    const onVisibility = () => {
      if (document.visibilityState === 'visible') sync()
    }
    const timer = window.setInterval(sync, SYNC_INTERVAL_MS)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [active])
}
