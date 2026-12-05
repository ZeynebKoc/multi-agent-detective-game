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
      return <p className="p-6">Yükleniyor…</p>
    case 'start':
      return <StartScreen />
    case 'unavailable':
      return <UnavailableScreen />
    case 'case-file':
      return (
        caseFile && (
          <main className="mx-auto max-w-2xl p-6">
            <CaseFileView mode="intro" caseFile={caseFile} />
          </main>
        )
      )
    case 'interrogation':
      return caseFile && <InterrogationScreen caseFile={caseFile} />
    case 'result':
      return caseFile && <ResultScreen caseFile={caseFile} />
  }
}

export default App
