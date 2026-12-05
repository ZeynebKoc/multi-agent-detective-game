import { useRef, useState } from 'react'

import type { ErrorCode } from '../api/errors'
import type { CaseFile } from '../api/types'
import AccusationBlock from '../components/AccusationBlock'
import ConversationLog from '../components/ConversationLog'
import ConversationPanel from '../components/ConversationPanel'
import HintDialog from '../components/HintDialog'
import Modal from '../components/Modal'
import NotesBox from '../components/NotesBox'
import PeopleBoard from '../components/PeopleBoard'
import TopBar from '../components/TopBar'
import { useGameStore } from '../game/store'
import { useRemaining } from '../game/useRemaining'
import { useStateSync } from '../game/useStateSync'
import CaseFileView from './CaseFileView'

type AskError = { characterId: string; code: ErrorCode }

export default function InterrogationScreen({ caseFile }: { caseFile: CaseFile }) {
  useStateSync()
  const remaining = useRemaining()
  const timeUp = remaining <= 0
  const hintsRemaining = useGameStore((s) => s.hintsRemaining)
  const hintsUsed = useGameStore((s) => s.hints.length)
  const timeLimit = useGameStore((s) => s.timeLimitSeconds ?? 0)
  const conversations = useGameStore((s) => s.conversations)
  const pending = useGameStore((s) => s.pending)
  const ask = useGameStore((s) => s.ask)

  const [showCaseFile, setShowCaseFile] = useState(false)
  const [showHints, setShowHints] = useState(false)
  const activeId = useGameStore((s) => s.activeCharacterId)
  const setActiveId = useGameStore((s) => s.setActiveCharacter)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [askingId, setAskingId] = useState<string | null>(null)
  const [askError, setAskError] = useState<AskError | null>(null)
  const panelRef = useRef<HTMLElement>(null)

  const activeIndex = caseFile.people.findIndex((p) => p.character_id === activeId)
  const active = activeIndex >= 0 ? caseFile.people[activeIndex] : null

  const interrogate = (characterId: string) => {
    setActiveId(characterId)
    // Below lg the columns are stacked, so bring the panel into view.
    if (window.matchMedia('(width < 64rem)').matches) {
      panelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  const clearErrorFor = (characterId: string) =>
    setAskError((e) => (e?.characterId === characterId ? null : e))

  const send = async (characterId: string) => {
    if (useGameStore.getState().pending) return
    setAskingId(characterId)
    clearErrorFor(characterId)
    // The answer goes to the person asked, even if the player has moved on.
    const ok = await ask(characterId, drafts[characterId] ?? '')
    setAskingId(null)
    if (ok) {
      setDrafts((d) => ({ ...d, [characterId]: '' }))
      clearErrorFor(characterId)
      return
    }
    const code = useGameStore.getState().error
    if (code) setAskError({ characterId, code })
  }

  return (
    // lg and up: the page itself does not scroll, each column scrolls on its own.
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <TopBar
        title={caseFile.title}
        remaining={remaining}
        timeLimit={timeLimit}
        hintsRemaining={hintsRemaining}
        hintsUsed={hintsUsed}
        onOpenHints={() => setShowHints(true)}
        onOpenCaseFile={() => setShowCaseFile(true)}
      />

      <div className="grid flex-1 grid-cols-1 lg:min-h-0 lg:grid-cols-[minmax(14rem,16rem)_minmax(30rem,1fr)_minmax(18rem,22rem)]">
        <aside className="side-panel side-panel-left flex min-w-0 flex-col border-b lg:min-h-0 lg:overflow-hidden lg:border-r lg:border-b-0">
          <NotesBox />
          <ConversationLog people={caseFile.people} />
          <AccusationBlock people={caseFile.people} timeUp={timeUp} />
        </aside>

        <main className="board-area desk relative min-w-0 p-4 sm:p-8 lg:min-h-0 lg:overflow-y-auto">
          <PeopleBoard
            people={caseFile.people}
            activeId={activeId}
            onInterrogate={interrogate}
          />
        </main>

        <aside
          ref={panelRef}
          className="side-panel side-panel-right flex min-w-0 flex-col border-t lg:min-h-0 lg:overflow-hidden lg:border-t-0 lg:border-l"
        >
          {active ? (
            <ConversationPanel
              key={active.character_id}
              person={active}
              tone={activeIndex}
              history={conversations[active.character_id] ?? []}
              draft={drafts[active.character_id] ?? ''}
              onDraftChange={(text) => setDrafts((d) => ({ ...d, [active.character_id]: text }))}
              onSend={() => void send(active.character_id)}
              onClose={() => setActiveId(null)}
              waiting={askingId === active.character_id}
              locked={pending}
              timeUp={timeUp}
              error={askError?.characterId === active.character_id ? askError.code : null}
            />
          ) : (
            <p className="p-4 text-muted">Sorgulamak için bir kartı çevirip Sorgula'ya basın.</p>
          )}
        </aside>
      </div>

      {showCaseFile && (
        <Modal
          label="Vaka Dosyası"
          onClose={() => setShowCaseFile(false)}
          className="desk m-0 h-dvh max-h-none w-full max-w-none overflow-y-auto p-4 sm:p-6"
        >
          <div className="paper mx-auto max-w-2xl p-6">
            <CaseFileView mode="read" caseFile={caseFile} onClose={() => setShowCaseFile(false)} />
          </div>
        </Modal>
      )}

      {showHints && <HintDialog timeUp={timeUp} onClose={() => setShowHints(false)} />}
    </div>
  )
}
