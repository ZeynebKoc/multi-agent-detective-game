import type { PersonCard } from '../api/types'
import { useGameStore } from '../game/store'
import Portrait from './Portrait'

export default function ConversationLog({ people }: { people: PersonCard[] }) {
  const conversations = useGameStore((s) => s.conversations)
  const activeId = useGameStore((s) => s.activeCharacterId)
  const anyQuestion = people.some((p) => (conversations[p.character_id] ?? []).length > 0)

  return (
    <section className="flex flex-col gap-2 p-3 lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
      <h2 className="section-title section-title-rule">Konuşmalar</h2>
      {!anyQuestion && <p className="text-muted">Henüz kimseyle konuşmadınız.</p>}
      <ul className="flex flex-col gap-2">
        {people.map((p, index) => {
          const history = conversations[p.character_id] ?? []
          const open =
            p.character_id === activeId
              ? 'border-gold shadow-[inset_0.1875rem_0_0_var(--color-gold)]'
              : ''
          return (
            <li key={p.character_id} className={`rounded border bg-card ${open}`}>
              <details>
                <summary className="flex cursor-pointer items-center gap-2 px-2 py-1.5">
                  <Portrait name={p.name} portraitId={p.character_id} tone={index} />
                  <span className="min-w-0 flex-1">{p.name}</span>
                  <span className="shrink-0 font-ui text-xs text-muted">{history.length} soru</span>
                </summary>
                {history.length > 0 && (
                  <ol className="flex flex-col gap-2 border-t p-2 text-[0.8125rem] [overflow-wrap:anywhere]">
                    {history.map((exchange, i) => (
                      <li key={i} className="flex flex-col gap-1">
                        <p className="font-ui">
                          <span className="font-bold">Siz:</span> {exchange.question}
                        </p>
                        <p>
                          <span className="font-bold">{p.name}:</span> {exchange.answer}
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
