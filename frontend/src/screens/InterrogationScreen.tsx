import { useState } from 'react'

import type { CaseFile } from '../api/types'
import HintDialog from '../components/HintDialog'
import Modal from '../components/Modal'
import PeopleBoard from '../components/PeopleBoard'
import TopBar from '../components/TopBar'
import { useGameStore } from '../game/store'
import { useRemaining } from '../game/useRemaining'
import { useStateSync } from '../game/useStateSync'
import CaseFileView from './CaseFileView'

export default function InterrogationScreen({ caseFile }: { caseFile: CaseFile }) {
  useStateSync()
  const remaining = useRemaining()
  const hintsRemaining = useGameStore((s) => s.hintsRemaining)
  const [showCaseFile, setShowCaseFile] = useState(false)
  const [showHints, setShowHints] = useState(false)

  return (
    // lg and up: the page itself does not scroll, each column scrolls on its own.
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <TopBar
        title={caseFile.title}
        remaining={remaining}
        hintsRemaining={hintsRemaining}
        onOpenHints={() => setShowHints(true)}
        onOpenCaseFile={() => setShowCaseFile(true)}
      />

      <div className="grid flex-1 grid-cols-1 lg:min-h-0 lg:grid-cols-[minmax(14rem,16rem)_minmax(30rem,1fr)_minmax(18rem,22rem)]">
        <aside className="min-w-0 border-b lg:min-h-0 lg:overflow-y-auto lg:border-r lg:border-b-0" />

        <main className="board-area min-w-0 p-4 sm:p-8 lg:min-h-0 lg:overflow-y-auto">
          <PeopleBoard people={caseFile.people} />
        </main>

        <aside className="flex min-w-0 flex-col border-t lg:min-h-0 lg:overflow-y-auto lg:border-t-0 lg:border-l">
          <p className="p-4">Sorgulamak için bir kartı çevirip Sorgula'ya basın.</p>
        </aside>
      </div>

      {showCaseFile && (
        <Modal
          label="Vaka Dosyası"
          onClose={() => setShowCaseFile(false)}
          className="m-0 h-dvh max-h-none w-full max-w-none overflow-y-auto"
        >
          <div className="mx-auto max-w-2xl p-6">
            <CaseFileView mode="read" caseFile={caseFile} onClose={() => setShowCaseFile(false)} />
          </div>
        </Modal>
      )}

      {showHints && <HintDialog timeUp={remaining <= 0} onClose={() => setShowHints(false)} />}
    </div>
  )
}
