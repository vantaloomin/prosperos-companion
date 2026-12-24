import { createElement, lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import type { Companion } from './types'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { useCompanion, useFollowPcTimezone, useWorkspaceSettings, type View } from './companion'
import { Conversation } from './features/conversation/Conversation'
import type { SettingsTab } from './features/settings/sections'
import { useReconcile } from './features/today/useReconcile'
import { useNotifications } from './features/notifications/useNotifications'
import { useTexts } from './features/conversation/useTexts'
import { Loading } from './components/Feedback'
import { ErrorNotice } from './components/ErrorNotice'
import { DebugBanner } from './features/settings/DebugBanner'
import { ReadyNotice } from './features/ready/ReadyNotice'
import { Profile } from './features/profile/Profile'
import { profileTab } from './features/profile/profileText'
import { Welcome } from './features/character/Welcome'
import { ReadyLine } from './features/setup/ReadyLine'
import { AiNotice } from './features/character/AiNotice'
import { useSidecarMode, useSidecarOpen } from './features/sidecar/store'
import { useChats } from './features/chats/useChats'
import { reach } from './features/notifications/useNotifications'
import { unreadOf } from './features/chats/chatText'
import { AppNav } from './features/nav/AppNav'
import { NewGroupHost } from './features/chats/NewGroupHost'
import { RAIL_IDS, fromToday } from './features/nav/navText'
import { useAppColors } from './features/settings/useAppColors'
import { useShowCityLink } from './features/world/useShowCity'
import { useObserver } from './features/watch/useObserver'
import { WatchBanner } from './features/watch/WatchBanner'
import { inChat } from './features/watch/watchText'
import { useResting } from './features/worlds/useResting'
import { TabResting } from './features/worlds/TabResting'

// Chat opens first, so it ships in the main bundle; every other view loads the first time it is opened.
const Character = lazy(() => import('./features/character/Character').then((m) => ({ default: m.Character })))
const AnotherCompanion = lazy(() => import('./features/character/AnotherCompanion').then((m) => ({ default: m.AnotherCompanion })))
const SwitchTo = lazy(() => import('./features/character/SwitchTo').then((m) => ({ default: m.SwitchTo })))
const Appearance = lazy(() => import('./features/appearance/Appearance').then((m) => ({ default: m.Appearance })))
const Portraits = lazy(() => import('./features/appearance/Portraits').then((m) => ({ default: m.Portraits })))
const Memories = lazy(() => import('./features/memories/Memories').then((m) => ({ default: m.Memories })))
const OurYear = lazy(() => import('./features/year/OurYear').then((m) => ({ default: m.OurYear })))
const Settings = lazy(() => import('./features/settings/Settings').then((m) => ({ default: m.Settings })))
const Today = lazy(() => import('./features/today/Today').then((m) => ({ default: m.Today })))
const Dating = lazy(() => import('./features/dating/Dating').then((m) => ({ default: m.Dating })))
const Story = lazy(() => import('./features/story/Story').then((m) => ({ default: m.Story })))
const Sidecar = lazy(() => import('./features/sidecar/Sidecar').then((m) => ({ default: m.Sidecar })))
const SidecarWindow = lazy(() => import('./features/sidecar/SidecarWindow').then((m) => ({ default: m.SidecarWindow })))
const SecretsPage = lazy(() => import('./features/groups/SecretsPage').then((m) => ({ default: m.SecretsPage })))
const GroupChat = lazy(() => import('./features/groups/GroupChat').then((m) => ({ default: m.GroupChat })))
const Worlds = lazy(() => import('./features/worlds/Worlds').then((m) => ({ default: m.Worlds })))
const WhoKnowsWho = lazy(() => import('./features/web/WhoKnowsWho').then((m) => ({ default: m.WhoKnowsWho })))
const CityMap = lazy(() => import('./features/map/CityMap').then((m) => ({ default: m.CityMap })))
const Feed = lazy(() => import('./features/feed/Feed').then((m) => ({ default: m.Feed })))
const ChatsHome = lazy(() => import('./features/chats/ChatsHome').then((m) => ({ default: m.ChatsHome })))
const ChooseWriter = lazy(() => import('./features/setup/ChooseWriter').then((m) => ({ default: m.ChooseWriter })))
const Watch = lazy(() => import('./features/watch/Watch').then((m) => ({ default: m.Watch })))

// Views outside the side rail: the phone's Chats list, worlds, the map and Who knows who opened from Today, and
// another companion made from the Character page, and the first run's model step.
const OTHER_VIEWS = new Set(['chats', 'secrets', 'secrets/today', 'worlds', 'people', 'map', 'watch', 'another', 'setup'])
const LINKED = ['settings/', 'match/', 'chat/', 'group/', 'map/']

function viewFromHash(): View {
  const id = window.location.hash.slice(1)
  // The Groups page became part of the Chats list (v1.3), so an old link opens the list.
  if (id === 'groups') return 'chats'
  return OTHER_VIEWS.has(id) || RAIL_IDS.has(id) || profileTab(id) || LINKED.some((prefix) => id.startsWith(prefix)) ? id as View : 'conversation'
}

export default function App() {
  const [view, setView] = useState<View>(viewFromHash)
  const companion = useCompanion()
  useReconcile(!!companion.data)
  useFollowPcTimezone()
  useEffect(() => {
    const sync = () => setView(viewFromHash())
    window.addEventListener('popstate', sync)
    return () => window.removeEventListener('popstate', sync)
  }, [])
  const go = useCallback((next: View) => { window.history.pushState(null, '', `#${next}`); setView(next) }, [])
  // Switching Settings tabs keeps the address deep-linkable without filling the back button with tabs.
  const openTab = useCallback((tab: SettingsTab) => { window.history.replaceState(null, '', `#settings/${tab}`); setView(`settings/${tab}`) }, [])
  useNotifications(!!companion.data, go)
  useShowCityLink(go)
  useTexts(!!companion.data)
  useChatLink(view, setView)
  const chats = useChats(!!companion.data).data?.chats ?? []
  // Unread one-to-one and group chats both count on Chats, on the rail and the phone's tab bar.
  const unread = { companion: unreadOf(chats, 'companion'), group: unreadOf(chats, 'group') }
  useFocusOnViewChange(view)
  useAppColors()
  const sidecarOpen = useSidecarOpen()
  // The dating app shows a download badge until the user has set it up (src/features/dating).
  const { installed: datingInstalled, app: datingApp } = useDatingStatus()
  const { watching, shown } = useWatchView(view)
  const { resting, main, world } = useResting()
  if (resting) return <div className="app-shell"><TabResting main={main} world={world} /></div>
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">Skip to content</a>
      <AppNav view={shown} go={go} datingInstalled={datingInstalled} datingApp={datingApp} unread={unread} watching={watching} />
      <main id="main" className="app-main" tabIndex={-1}>
        <DebugBanner onOpen={() => go('settings/data')} />
        <ReadyNotice openModels={() => go('settings/models')} />
        <WatchBanner inChat={inChat(shown)} onOpen={() => go('watch')} />
        {companion.isPending ? <Loading label="Opening your companion" />
          : companion.isError ? <ErrorNotice error={companion.error} />
            : <Suspense fallback={<Loading label="Opening" />}><CurrentView view={shown} companion={companion.data ?? null} go={go} openTab={openTab} /></Suspense>}
      </main>
      {sidecarOpen && <SidecarHost view={view} go={go} />}
      <NewGroupHost go={go} />
      <AiNotice />
    </div>
  )
}

/** The sidecar docked beside the app, or in its own window (src/features/sidecar/popout.ts). */
function SidecarHost({ view, go }: { view: View; go: (view: View) => void }) {
  const mode = useSidecarMode()
  return (
    <Suspense fallback={null}>
      {mode === 'window' ? <SidecarWindow><Sidecar view={view} go={go} windowed /></SidecarWindow> : <Sidecar view={view} go={go} />}
    </Suspense>
  )
}

/** Just watching (src/features/watch): the app opens on the Watching page, and the nav has it in Matchlight's place. */
function useWatchView(view: View): { watching: boolean; shown: View } {
  const watching = !!useObserver().data?.watching
  return { watching, shown: watching && view === 'conversation' && !window.location.hash.slice(1) ? 'watch' : view }
}

/** #chat/<id>, from a notification tapped while the app was closed: open that companion's chat. */
function useChatLink(view: View, setView: (view: View) => void) {
  const client = useQueryClient()
  useEffect(() => {
    if (!view.startsWith('chat/')) return
    // The chat takes this address's place, so Back does not open it again.
    const open = (next: View) => { window.history.replaceState(null, '', `#${next}`); setView(next) }
    void reach(client, open, 'conversation', decodeURIComponent(view.slice(5)))
  }, [view, client, setView])
}

/**
 * A button inside a view that opens another view is gone once it renders, which leaves focus on the
 * page body. Start the new view from its top instead; focus on a nav button or set by the view stays.
 */
function useFocusOnViewChange(view: View) {
  const first = useRef(true)
  useEffect(() => {
    if (first.current) { first.current = false; return }
    if (document.activeElement === document.body) document.getElementById('main')?.focus({ preventScroll: true })
  }, [view])
}

/** No companion yet: the welcome, then the model step, then creating them. */
function FirstRun({ view, go }: { view: View; go: (view: View) => void }) {
  if (view === 'setup') return <ChooseWriter go={go} />
  return view === 'character' ? <><ReadyLine /><Character companion={null} go={go} /></> : <Welcome go={go} />
}

interface CurrentViewProps { view: View; companion: Companion | null; go: (view: View) => void; openTab: (tab: SettingsTab) => void }

function CurrentView({ view, companion, go, openTab }: CurrentViewProps) {
  const loraMaker = useWorkspaceSettings().data?.lora_maker
  // Settings, the dating app, the story and group chats belong to the workspace, so they open with or without a companion.
  if (inWorkspace(view)) return <WorkspaceView view={view} companion={companion} go={go} openTab={openTab} />
  // With the LoRA creator switched off (the default), an old #appearance link opens the Character page.
  const shown = view === 'appearance' && !loraMaker ? 'character' : view
  if (!companion) return <FirstRun view={shown} go={go} />
  const page = shown === 'character' ? <Character companion={companion} go={go} /> : <CompanionView view={shown} companion={companion} go={go} />
  return profileTab(shown) ? <Profile companion={companion} view={shown} go={go}>{page}</Profile> : page
}

const WORKSPACE = new Set(['chats', 'worlds', 'watch', 'settings', 'story', 'dating', 'secrets', 'secrets/today'])

function inWorkspace(view: View) {
  return WORKSPACE.has(view) || ['settings/', 'match/', 'group/'].some((prefix) => view.startsWith(prefix))
}

function WorkspaceView({ view, companion, go, openTab }: CurrentViewProps) {
  // Back to where the user came from, or, opened from a link, to the page it belongs under.
  const back = (home: View) => () => { if (window.history.length > 1) window.history.back(); else go(home) }
  const page = { story: <Story go={go} />, chats: <ChatsHome go={go} />, worlds: <Worlds go={go} />, watch: <Watch go={go} />, dating: <Dating go={go} />,
    secrets: <SecretsPage onBack={back('chats')} />, 'secrets/today': <SecretsPage onBack={back('today')} /> }[view as string]
  if (page) return page
  if (view.startsWith('group/')) return <GroupChat key={view} id={decodeURIComponent(view.slice(6))} go={go} />
  if (view.startsWith('match/')) return <SwitchTo townKey={decodeURIComponent(view.slice(6))} go={go} />
  return <Settings companion={companion} tab={view.split('/')[1]} onTab={openTab} onHome={() => go('settings')} onCreate={() => go('character')} />
}

/** Memories, and Our year so far opened from it. */
function MemoriesView({ view, companion, go }: { view: View; companion: Companion; go: (view: View) => void }) {
  return view === 'year' ? <OurYear companion={companion} go={go} /> : <Memories companion={companion} go={go} />
}

function isNewMain(view: View) {
  return view.startsWith('cast/') || view === 'another'
}

/** Someone new becoming the main character: a townsperson, or another companion made from scratch. */
function NewMain({ view, companion, go }: { view: View; companion: Companion; go: (view: View) => void }) {
  return view === 'another' ? <AnotherCompanion companion={companion} go={go} /> : <SwitchTo townKey={decodeURIComponent(view.slice(5))} go={go} />
}

function CompanionView({ view, companion, go }: { view: View; companion: Companion; go: (view: View) => void }) {
  if (isNewMain(view)) return <NewMain view={view} companion={companion} go={go} />
  const page = { appearance: Appearance, portraits: Portraits, today: Today, feed: Feed }[view as string]
  if (page) return createElement(page, { companion, go })
  // The rail's Posts page: the same posts as the profile's tab, as a page of their own.
  if (view === 'posts') return <Feed companion={companion} go={go} page />
  if (fromToday(view)) return view === 'people' ? <WhoKnowsWho go={go} /> : <CityMap companion={companion} place={view.startsWith('map/') ? decodeURIComponent(view.slice(4)) : null} go={go} />
  if (profileTab(view) === 'memories') return <MemoriesView view={view} companion={companion} go={go} />
  return <Conversation companion={companion} go={go} />
}

/** Whether Matchlight is set up yet, and whether it is a phone app in this world, for the nav's badge. */
function useDatingStatus(): { installed: boolean; app: boolean } {
  const data = useQuery({ queryKey: ['dating-status'], queryFn: () => api<{ installed: boolean; app?: boolean }>('/dating/status') }).data
  return { installed: data?.installed ?? true, app: data?.app ?? true }
}
