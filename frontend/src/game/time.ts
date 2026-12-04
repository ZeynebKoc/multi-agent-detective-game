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
