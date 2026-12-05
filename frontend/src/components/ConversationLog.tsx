import type { PersonCard } from '../api/types'
import { initials } from '../game/format'
import { useGameStore } from '../game/store'

export default function ConversationLog({ people }: { people: PersonCard[] }) {
  const conversations = useGameStore((s) => s.conversations)
  const anyQuestion = people.some((p) => (conversations[p.character_id] ?? []).length > 0)

  return (
    <section className="flex flex-col gap-2 p-3 lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
      <h2 className="text-lg">Konuşmalar</h2>
      {!anyQuestion && <p>Henüz kimseyle konuşmadınız.</p>}
      <ul className="flex flex-col gap-2">
        {people.map((p) => {
          const history = conversations[p.character_id] ?? []
          return (
            <li key={p.character_id} className="border">
              <details>
                <summary className="flex cursor-pointer items-center gap-2 p-2">
                  <span
                    className="flex h-8 w-8 shrink-0 items-center justify-center border"
                    aria-hidden="true"
                  >
                    {initials(p.name)}
                  </span>
                  <span className="min-w-0 flex-1">{p.name}</span>
                  <span className="shrink-0">{history.length} soru</span>
                </summary>
                {history.length > 0 && (
                  <ol className="flex flex-col gap-2 border-t p-2 [overflow-wrap:anywhere]">
                    {history.map((exchange, i) => (
                      <li key={i} className="flex flex-col gap-1">
                        <p>
                          <span>Siz:</span> {exchange.question}
                        </p>
                        <p>
                          <span>{p.name}:</span> {exchange.answer}
                        </p>
                      </li>
                    ))}
                  </ol>
                )}
              </details>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
