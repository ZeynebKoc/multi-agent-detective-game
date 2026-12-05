import { useEffect } from 'react'

import { currentScreen } from './game/screen'
import { useGameStore } from './game/store'
import CaseFileView from './screens/CaseFileView'
import InterrogationScreen from './screens/InterrogationScreen'
import ResultScreen from './screens/ResultScreen'
import StartScreen from './screens/StartScreen'
import UnavailableScreen from './screens/UnavailableScreen'

function App() {
  const screen = useGameStore(currentScreen)
  const caseFile = useGameStore((s) => s.caseFile)

  useEffect(() => {
    void useGameStore.getState().restore()
  }, [])

  switch (screen) {
    case 'loading':
      return (
        <div className="desk min-h-dvh p-6">
          <p className="font-ui text-band-text">Yükleniyor…</p>
        </div>
      )
    case 'start':
      return <StartScreen />
    case 'unavailable':
      return <UnavailableScreen />
    case 'case-file':
      return (
        caseFile && (
          <div className="desk min-h-dvh p-4 sm:p-6">
            <main className="paper mx-auto max-w-2xl p-6">
              <CaseFileView mode="intro" caseFile={caseFile} />
            </main>
          </div>
        )
      )
    case 'interrogation':
      return caseFile && <InterrogationScreen caseFile={caseFile} />
    case 'result':
      return caseFile && <ResultScreen caseFile={caseFile} />
  }
}

export default App
