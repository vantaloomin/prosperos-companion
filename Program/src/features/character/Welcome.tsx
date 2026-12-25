import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../api'
import { useWorkspaceSettings, type View } from '../../companion'
import type { Connection, LifeSettings } from '../../types'
import { usePhoneStatus } from '../phone/phoneAccess'
import { nextStep, WELCOME_LEDE, writesLine } from './welcomeText'
import { YourName } from './YourName'
import { RealismPresets } from '../settings/RealismPresets'
import { matchPreset } from '../settings/presetChoices'
import { LIFE_KEY } from '../settings/useLifeSettings'
import { DownloadProgress } from '../ready/DownloadProgress'
import { isActive, modelOf, offered, type ReadyView } from '../ready/readyText'
import { useReady } from '../ready/useReady'
import { useOtherTab } from '../worlds/useOtherTab'
import { BackTo, FeelsLike } from './WorldArrival'
import { arrivalLede, useArrival, type Arrival } from './arrivalText'
import { useWatchActions } from '../watch/useObserver'

/** The first screen with no companion (Iris, companion-design/v171-first-run-models-direction.md): what the app is,
 * the user's name, and one main button for what comes next. Everything else is optional and stays quiet. */
export function Welcome({ go }: { go: (view: View) => void }) {
  // Shares the Settings cache entry, so a model saved there counts here.
  const model = useQuery({ queryKey: ['connection'], queryFn: () => api<{ connection: Connection | null }>('/connection').then((data) => data.connection) }).data
  const { progress, builtin } = useDownload(!!model)
  const next = nextStep(model, !!progress && progress.status !== 'cancelled')
  const arrival = useArrival()
  return (
    <section className="welcome">
      <WelcomeHeader arrival={arrival} />
      {!arrival && <YourName />}
      {progress && <DownloadProgress view={progress} />}
      {model && <p className="subtle welcome-writer">{writesLine(model, builtin)} · <button type="button" className="text-button inline" onClick={() => go('settings/models')}>Change</button></p>}
      {next && <button type="button" className="button primary welcome-next" onClick={() => go(next.view)}>{next.label}</button>}
      <Optional arrival={arrival} modelLess={!!next?.modelLess} go={go} />
    </section>
  )
}

/** "Set it up for me" belongs to this computer and the app's main copy: not a phone's to follow, nor the other tab's. */
function useDownload(connected: boolean) {
  const otherTab = useOtherTab()
  const remote = !!usePhoneStatus().data?.remote || otherTab
  const ready = useReady(!remote).data
  return { progress: offered(ready, connected, remote) && isActive(ready) ? ready : undefined, builtin: builtinName(ready) }
}

/** Where they are when they just arrived in a new world; the app's name on a first run. */
function WelcomeHeader({ arrival }: { arrival: Arrival | null }) {
  return (<>
    <p className="eyebrow">{arrival ? `New world · ${arrival.city}` : 'Prospero’s Companion'}</p>
    <h1>Meet someone new</h1>
    <p className="lede">{arrival ? arrivalLede(arrival) : WELCOME_LEDE}</p>
  </>)
}

/** What nobody has to choose, as quiet buttons under the main one. How it should feel is already picked (Vanta,
 * 2026-10-10), so the first run names the pick and opens the others on a tap; a later world says the user's own. */
function Optional({ arrival, modelLess, go }: { arrival: Arrival | null; modelLess: boolean; go: (view: View) => void }) {
  const [feel, setFeel] = useState(false)
  const { change } = useWatchActions()
  const [error, setError] = useState('')
  // Observer mode (companion/observer.py): no companion is needed to watch the town go on.
  const watch = async () => {
    try { await change({ watching: true }); go('watch') } catch (failure) { setError(failure instanceof Error ? failure.message : 'That did not work. Try again.') }
  }
  return <>
    {arrival?.previous && <BackTo world={arrival.previous} />}
    <div className="welcome-optional">
      {modelLess && <button type="button" className="text-button" onClick={() => go('character')}>Create without a model for now</button>}
      {!arrival && <FeelButton open={feel} onToggle={() => setFeel(!feel)} />}
      <button type="button" className="text-button" onClick={() => void watch()}>Just watch this city</button>
    </div>
    {error && <p className="error-text" role="alert">{error}</p>}
    {arrival ? <FeelsLike go={go} /> : feel && <RealismPresets heading="welcome-presets-heading" title="How should it feel?" intro="You can change it any time in Settings > Realism." />}
  </>
}

function FeelButton({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  const workspace = useWorkspaceSettings()
  const life = useQuery({ queryKey: LIFE_KEY, queryFn: () => api<LifeSettings>('/life/settings') })
  if (!life.data || !workspace.data) return null
  return <button type="button" className="text-button" aria-expanded={open} onClick={onToggle}>Feels like: {matchPreset(life.data, workspace.data)?.short ?? 'Your own mix'}</button>
}

/** The built-in model's name once it does the chat job. */
const builtinName = (ready?: ReadyView) => ready?.status === 'ready' && ready.in_use ? modelOf(ready).name : ''
