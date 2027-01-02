import { useEffect, useRef, type RefObject } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { BookOpen, ChevronLeft, GitBranch, Lightbulb, Phone, Search, Sparkles, UsersRound } from 'lucide-react'
import { api } from '../../api'
import { COMPANION_KEY, type View } from '../../companion'
import type { Companion } from '../../types'
import type { MenuEntry, MenuItem } from '../../components/Menu'
import { usePhone } from '../../components/usePhone'
import { usePortrait } from './portrait'
import { useLocalTime } from './clock'
import { StatusText } from '../status/StatusLine'
import { sameClock } from '../status/statusText'
import { ListButton } from '../chats/ListButton'
import { useSidecarOpen, useSidecarWaiting } from '../sidecar/store'
import { toggleSidecar } from '../sidecar/toggle'
import { useEraWords, useMagicCalls } from '../world/useEraWords'
import { say } from '../world/eraWords'
import { useWhere } from './useWhere'
import { useChatStyle } from './useChatStyle'
import { useChatWeather } from './useChatWeather'
import { weatherWord } from './weather'
import { WHERE_KEY, canCall, type WhereState } from './whereText'
import { ChatMenu } from './ChatMenu'
import { firstName } from '../watch/watchText'

type Props = { companion: Companion; searching: boolean; searchButton: RefObject<HTMLButtonElement | null>; onSearch: () => void; timeline: string | null; onTimelines: () => void; onGroups?: () => void; onBack?: () => void; go: (view: View) => void; onProfile: () => void }

/**
 * The chat's header (style guide: Chat header): the panel button, their picture and name, one status line, then at
 * most four buttons: Call, Search, Sidecar and ⋯. Timelines, Start a group, Export and the chat style live under ⋯,
 * and on a phone Call and Search move there too. Their name (or picture) opens their profile: Posts, Memories, Character.
 */
export function ConversationHeader({ companion, searching, searchButton, onSearch, timeline, onTimelines, onGroups, onBack, go, onProfile }: Props) {
  const name = companion.version.name
  const portrait = usePortrait()
  const phone = usePhone()
  const call = useCall(name)
  const meet = useMeetInStory(companion)
  const items: MenuEntry[] = [
    ...(phone ? phoneItems(call, onSearch) : []),
    ...(meet ? [meet] : []),
    { label: 'Timelines', icon: GitBranch, onSelect: onTimelines },
    ...(onGroups ? [{ label: `Start a group with ${name}`, icon: UsersRound, onSelect: onGroups }] : []),
  ]
  return (
    <header className="conversation-header">
      {/* On a phone the way back to the Chats list, as every messaging app has; the side list does it on a wide screen. */}
      {onBack && <button type="button" className="icon-button chat-back phone-only" aria-label="Chats" onClick={onBack}><ChevronLeft aria-hidden="true" /></button>}
      <ListButton go={go} />
      {/* The picture is a mouse shortcut to the same profile the name opens, so keyboards and screen readers meet it once. */}
      <button type="button" className="portrait-button" tabIndex={-1} aria-hidden="true" onClick={onProfile}>
        {portrait ? <img className="portrait" src={portrait} alt="" /> : <span className="portrait">{name.slice(0, 1).toUpperCase()}</span>}
      </button>
      <div className="conversation-title">
        <h1><button type="button" className="name-button" title="Open profile" onClick={onProfile}>{name}</button></h1>
        <StatusLine companion={companion} timeline={timeline} phone={phone} />
      </div>
      {!phone && <WideButtons call={call} searching={searching} searchButton={searchButton} onSearch={onSearch} />}
      <SidecarButton />
      <ChatMenu threadId={companion.active_timeline_id} items={items} />
    </header>
  )
}

/** "Meet Mira in Story" under ⋯, while their day has them somewhere the Story can go and the two are not together
 * there already (companion/story.py for_chat): the story goes to them, as "Go to Mira" does in the Story. */
function useMeetInStory(companion: Companion): MenuItem | null {
  const client = useQueryClient()
  const where = useWhere().data
  const found = where?.story?.meet
  if (!found) return null
  const meet = async () => {
    // Already where they are: there is nowhere to go first.
    if (!found.here) try { await api('/story/find', { key: `companion:${companion.id}` }) } catch { /* The Story says where it is when it opens. */ }
    void client.invalidateQueries({ queryKey: ['story'] })
    window.location.hash = '#story'
  }
  return { label: `Meet ${firstName(companion.version.name)} in Story`, icon: BookOpen, onSelect: () => void meet() }
}

/** On a phone, Call and Search wait under ⋯ so the name keeps its room. */
function phoneItems(call: MenuItem | null, onSearch: () => void): MenuItem[] {
  return [...(call ? [call] : []), { label: 'Search messages', icon: Search, onSelect: onSearch }]
}

function WideButtons({ call, searching, searchButton, onSearch }: { call: MenuItem | null; searching: boolean; searchButton: RefObject<HTMLButtonElement | null>; onSearch: () => void }) {
  const CallIcon = call?.icon ?? Phone
  return <>
    {call && <button type="button" className="icon-button" aria-label={call.label} title={call.label} onClick={call.onSelect}><CallIcon aria-hidden="true" /></button>}
    <button ref={searchButton} type="button" className="icon-button" aria-label="Search messages" title="Search messages" aria-expanded={searching} onClick={onSearch}><Search aria-hidden="true" /></button>
  </>
}

/**
 * One line under the name: what they're up to, their time and the neighbourhood ("just vibing · 2:22 PM their time ·
 * Fells Point"). A phone keeps only the status and the time ("just vibing · 9:51 PM"), and the status gives way first so
 * the time always shows. Together in one place it keeps only where ("Club Charles"), since their clock is yours (Iris,
 * 2027-01-02). A side timeline leads, so it is never mistaken for the main one.
 */
function StatusLine({ companion, timeline, phone }: { companion: Companion; timeline: string | null; phone: boolean }) {
  const time = useLocalTime(companion.version.definition.timezone, phone)
  useFreshStatus()
  const sky = useRetroWeather()
  const rest = [timeline, ...timeAndPlace(companion, time, phone), sky].filter(Boolean).join(' · ')
  return (
    <p className="conversation-status">
      <StatusText name={companion.version.name} status={companion.status} />
      {rest && companion.status?.text && <span className="meta-sep" aria-hidden="true">·</span>}
      {rest && <span className="conversation-meta">{rest}</span>}
    </p>
  )
}

/** Their time and, on a wide screen, where they live. Neither while together: the status says where they are, their time
 * is yours, and where they live would read as somewhere else. */
function timeAndPlace({ status, version }: Companion, time: string | null, phone: boolean) {
  if (sameClock(status)) return []
  return phone ? [time] : [time && `${time} their time`, version.definition.location?.split(',')[0]]
}

/** The status comes with the companion and the strip above the composer on its own: when the strip's where changes (a
 * visit begins, ends or is called off), the status is read again, so the two never disagree. */
function useFreshStatus() {
  const client = useQueryClient()
  const where = useWhere().data
  const now = where && `${where.state}:${where.kind}:${where.text}`
  const before = useRef(now)
  useEffect(() => {
    if (before.current && now && before.current !== now) void client.invalidateQueries({ queryKey: COMPANION_KEY })
    before.current = now
  }, [now, client])
}

/** Retro IM shows the weather as a word in its title bar and nothing else: the window is period chrome (Iris). */
function useRetroWeather(): string {
  const weather = useChatWeather()
  return useChatStyle().style === 'retro' ? weatherWord(weather) : ''
}

/** Call them (companion/life/calls.py): they pick up when they are free, and the strip above the composer shows the
 * call. Nothing while you are together or a call is on or ringing. */
function useCall(name: string): MenuItem | null {
  const client = useQueryClient()
  const where = useWhere().data
  const label = say(useEraWords(), 'call_to', name)
  const magic = useMagicCalls()
  if (!canCall(where)) return null
  const call = async () => {
    const found = await api<WhereState>('/life/calls', {}).catch(() => undefined)
    if (found) client.setQueryData(WHERE_KEY, found)
    void client.invalidateQueries({ queryKey: WHERE_KEY })
    void client.invalidateQueries({ queryKey: ['chats'] })
  }
  return { label, icon: magic ? Sparkles : Phone, onSelect: () => void call() }
}

/** The sidecar opens beside the chat, on a wide screen as on a phone (it left the side rail in 1.3). */
function SidecarButton() {
  const open = useSidecarOpen()
  const waiting = useSidecarWaiting()
  const label = waiting ? 'Sidecar, something waiting' : 'Sidecar'
  return (
    <button type="button" className="icon-button sidecar-button" aria-label={label} title="Sidecar" aria-pressed={open} onClick={() => toggleSidecar(open)}>
      <Lightbulb aria-hidden="true" />{waiting && <span className="nav-dot" aria-hidden="true" />}
    </button>
  )
}
