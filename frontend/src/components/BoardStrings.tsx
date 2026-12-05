import { useLayoutEffect, useRef, useState } from 'react'

type Point = [number, number]

const LINKS: [number, number][] = [
  [0, 1],
  [2, 3],
  [0, 3],
  [1, 2],
]

function threadPath([x1, y1]: Point, [x2, y2]: Point): string {
  const sag = Math.hypot(x2 - x1, y2 - y1) * 0.06
  return `M${x1} ${y1}Q${(x1 + x2) / 2} ${(y1 + y2) / 2 + sag} ${x2} ${y2}`
}

export default function BoardStrings({ count }: { count: number }) {
  const ref = useRef<SVGSVGElement>(null)
  const [pins, setPins] = useState<Point[]>([])

  useLayoutEffect(() => {
    const board = ref.current?.parentElement
    if (!board) return

    // Pins sit on each card's anchor, rotation included, in board content coordinates.
    const measure = () => {
      const box = board.getBoundingClientRect()
      const anchors = board.querySelectorAll('[data-board-anchor]')
      setPins(
        Array.from(anchors, (anchor) => {
          const r = anchor.getBoundingClientRect()
          return [
            r.left - box.left + board.scrollLeft - board.clientLeft,
            r.top - box.top + board.scrollTop - board.clientTop,
          ]
        }),
      )
    }

    let frame = requestAnimationFrame(measure)
    const schedule = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(measure)
    }
    const observer = new ResizeObserver(schedule)
    observer.observe(board)
    window.addEventListener('resize', schedule)
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      window.removeEventListener('resize', schedule)
    }
  }, [count])

  const threads = LINKS.filter(([a, b]) => pins[a] && pins[b]).map(([a, b]) =>
    threadPath(pins[a], pins[b]),
  )

  return (
    <svg
      ref={ref}
      className="pointer-events-none absolute inset-0 z-[6] hidden h-full w-full overflow-visible sm:block"
      aria-hidden="true"
    >
      <defs>
        <radialGradient id="board-pin" cx=".35" cy=".3" r=".75">
          <stop offset="0" stopColor="#fff1c4" />
          <stop offset=".3" stopColor="#d9b466" />
          <stop offset=".75" stopColor="#9c7633" />
          <stop offset="1" stopColor="#5e4419" />
        </radialGradient>
        <filter id="board-shadow" x="-20%" y="-20%" width="140%" height="160%">
          <feDropShadow dx="1.5" dy="3.5" stdDeviation="1.4" floodColor="#000" floodOpacity=".55" />
        </filter>
      </defs>
      {threads.map((d, i) => (
        <g key={i}>
          <path
            d={d}
            fill="none"
            stroke="#c45a28"
            strokeWidth="1.7"
            strokeLinecap="round"
            filter="url(#board-shadow)"
          />
          <path
            d={d}
            fill="none"
            stroke="#e8894a"
            strokeWidth=".6"
            strokeLinecap="round"
            opacity=".7"
            transform="translate(-.4 -.5)"
          />
        </g>
      ))}
      {pins.map(([x, y], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r="5" fill="url(#board-pin)" filter="url(#board-shadow)" />
          <circle cx={x - 1.5} cy={y - 1.6} r="1.2" fill="#fff8e0" opacity=".8" />
        </g>
      ))}
    </svg>
  )
}
