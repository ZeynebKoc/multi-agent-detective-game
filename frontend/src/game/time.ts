// Last remaining time from the server and when it arrived (performance.now, ms).
export interface ClockAnchor {
  remainingSeconds: number
  receivedAt: number
}

export function displayRemaining(
  anchor: ClockAnchor | null,
  now: number,
  running: boolean,
  timeLimitSeconds: number,
): number {
  if (anchor === null) return timeLimitSeconds
  if (!running) return anchor.remainingSeconds
  const elapsed = (now - anchor.receivedAt) / 1000
  return Math.max(0, Math.ceil(anchor.remainingSeconds - elapsed))
}

// While the game runs, a server value never moves the countdown up.
export function nextAnchor(
  current: ClockAnchor | null,
  wasRunning: boolean,
  stillRunning: boolean,
  serverSeconds: number,
  now: number,
): ClockAnchor {
  const fresh = { remainingSeconds: serverSeconds, receivedAt: now }
  if (current === null) return fresh
  // Not running before or after: the value is frozen and already shown.
  if (!wasRunning) return stillRunning ? fresh : current
  const local = displayRemaining(current, now, true, 0)
  if (serverSeconds <= local) return fresh
  return stillRunning ? current : { remainingSeconds: local, receivedAt: now }
}
