import { useEffect, useState } from 'react'

import { remainingSeconds, useGameStore } from './store'

// Remaining seconds, re-read once a second.
export function useRemaining(): number {
  const [now, setNow] = useState(() => performance.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(performance.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  return useGameStore((s) => remainingSeconds(s, now))
}
