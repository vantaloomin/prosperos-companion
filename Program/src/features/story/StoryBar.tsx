import { useState } from 'react'
import { ChevronDown, ChevronUp, Download, Ellipsis, Eraser, Footprints, Home, Map as MapIcon, MapPin, Moon, SquarePlus, Users } from 'lucide-react'
import type { View } from '../../companion'
import type { Story, StoryPlan, StoryScene } from '../../types'
import { Menu, type MenuEntry } from '../../components/Menu'
import { usePhone } from '../../components/usePhone'
import { EXPORT_FORMATS, download } from '../chats/exportText'
import { Thumb } from '../conversation/ChatMenu'
import { useChatStyle } from '../conversation/useChatStyle'
import { STORY_STYLES } from './storyStyles'
import { aroundText, barText, leavePlan, planParts, planText, sceneTime, spotsText, usuallyText, whereText } from './storyText'
import { ClearPages } from './StoryChapters'
import { endedChapter } from './startOverText'
import { GoElsewhere, type MoveTo } from './StoryMove'
import { PeopleToFind, StoryPeople } from './StoryPeople'
import { useBarOpen } from './useBarOpen'

interface Props {
  story: Story; busy: boolean; go: (view: View) => void
  onMove: (body: MoveTo) => Promise<void>
  /** Ends the plan being played here and goes home, as Head home does in their chat (companion/story.py `head_home`). */
  onHome: () => void
  onFind: (key: string) => void; onSay: (line: string) => void; onPart: (companionId: string) => void
  onChapter: () => void; onClear: (startOver: string[]) => Promise<void>
}

/** The Story's bar (the primary tester, 1.7.1): where the story is in two short lines, so the page keeps the room.
 * One thing opens under it at a time: going somewhere else, the people, or with the arrow everything about the
 * scene. Only the arrow's state is remembered; the others close once they are used, and the menu closes them all. */
export function StoryBar(props: Props) {
  const { story, busy, go, onMove, onFind, onSay, onPart } = props
  const { scene } = story
  const [full, setFull] = useBarOpen()
  const [panel, setPanel] = useState<Panel | null>(null)
  const showing = panel ?? (full ? 'all' : null)
  const onMap = () => go(`map/${encodeURIComponent(scene.place.id)}`)
  const used = <T,>(act: (value: T) => void) => (value: T) => { setPanel(null); act(value) }
  const people = <>
    <StoryPeople people={story.people} companions={story.companions} city={scene.city.name} canSwitch={story.can_switch} go={go} open={panel === 'people'}
      onFind={used(onFind)} onSay={used(onSay)} busy={busy} onPart={used(onPart)} />
    <PeopleToFind count={story.to_find} busy={busy} onFind={used(onFind)} />
  </>
  return (
    <header className="story-header">
      <h1 id="story-heading" className="visually-hidden">Story</h1>
      <div className="story-bar">
        <Where scene={scene} full={showing === 'all'} />
        <BarButtons {...props} showing={showing} onMap={onMap} onPanel={(which) => setPanel(panel === which ? null : which)}
          onFull={() => { setPanel(null); setFull(showing !== 'all') }} onMenu={() => { setPanel(null); setFull(false) }} />
      </div>
      {showing === 'move' && <GoElsewhere scene={scene} onDone={() => setPanel(null)} onMove={onMove} />}
      {showing === 'people' && <div key="people" className="story-panel">{people}</div>}
      {showing === 'all' && <div key="all" className="story-panel"><Details scene={scene} onMoving={() => setPanel('move')} onMap={onMap} />{people}</div>}
    </header>
  )
}

type Panel = 'move' | 'people'

/** The place, then one line about now; with the details open under the bar, the place in full and no second line. */
function Where({ scene, full }: { scene: StoryScene; full: boolean }) {
  const phone = usePhone()
  return (
    <div className={full ? 'story-where story-where-full' : 'story-where'}>
      <p className="story-place"><MapPin aria-hidden="true" /><strong>{full ? whereText(scene) : scene.place.name}</strong></p>
      {!full && (phone && scene.plan ? <PlanNow plan={scene.plan} /> : <p className="story-now subtle" title={barText(scene, false)}>{barText(scene, phone)}</p>)}
    </div>
  )
}

/** A plan being played, on a phone: "Dinner with Mira until 9 PM", whole or with its first part cut short. */
function PlanNow({ plan }: { plan: StoryPlan }) {
  const [what, until] = planParts(plan)
  return <p className="story-now story-plan-now subtle"><span>{what}</span> <span>{until}</span></p>
}

interface ButtonProps extends Props { showing: Panel | 'all' | null; onMap: () => void; onPanel: (which: Panel) => void; onFull: () => void; onMenu: () => void }

/** Four at most. On a phone going somewhere else is in the menu, and its place is kept for the way out of a plan being
 * played (Iris: it is always in sight). */
function BarButtons({ story, busy, showing, onMap, onPanel, onFull, onMenu, onHome, onChapter, onClear }: ButtonProps) {
  const { plan } = story.scene
  const phone = usePhone()
  const count = story.people.length + story.companions.length + story.to_find
  const [arrow, Arrow] = showing === 'all' ? ["Hide today's details", ChevronUp] : ["Show today's details", ChevronDown]
  return (
    <div className="story-bar-buttons">
      {plan && <LeavePlan plan={plan} busy={busy} onHome={onHome} small={phone} />}
      {!phone && <button type="button" className="icon-button" aria-label="Go somewhere else" title="Go somewhere else" aria-expanded={showing === 'move'} onClick={() => onPanel('move')}><Footprints aria-hidden="true" /></button>}
      {count > 0 && <button type="button" className="icon-button story-count" aria-label={`People here and nearby (${count})`} title="People here and nearby" aria-expanded={showing === 'people'} onClick={() => onPanel('people')}><Users aria-hidden="true" /><span aria-hidden="true">{count}</span></button>}
      <StoryMenu story={story} busy={busy} onOpen={onMenu} onMap={onMap} onMoving={phone ? () => onPanel('move') : undefined} onChapter={onChapter} onClear={onClear} />
      <button type="button" className="icon-button" aria-label={arrow} title={arrow} aria-expanded={showing === 'all'} onClick={onFull}><Arrow aria-hidden="true" /></button>
    </div>
  )
}

interface MenuProps extends Pick<Props, 'story' | 'busy' | 'onChapter' | 'onClear'> { onOpen: () => void; onMap: () => void; onMoving?: () => void }

/** The Story's ⋯: the map, what to do with the written pages, and how the page looks. */
function StoryMenu({ story, busy, onOpen, onMap, onMoving, onChapter, onClear }: MenuProps) {
  const [clearing, setClearing] = useState(false)
  const items: MenuEntry[] = [
    ...(onMoving ? [{ label: 'Go somewhere else…', icon: Footprints, onSelect: onMoving }] : []),
    { label: 'Map', icon: MapIcon, onSelect: onMap },
    ...(story.messages.length ? pageItems(story, busy, onChapter, () => setClearing(true)) : []),
  ]
  return <>
    <Menu label="More" icon={Ellipsis} items={items} footer={<StyleChoice />} className="chat-menu" onOpen={onOpen} />
    {clearing && <ClearPages people={story.people} chapter={endedChapter(story.next_chapter)} onClose={() => setClearing(false)} onClear={onClear} />}
  </>
}

/** What there is to do with the written pages: keep a copy, start a new chapter (nothing is cleared), or clear them. */
function pageItems(story: Story, busy: boolean, onChapter: () => void, onClear: () => void): MenuEntry[] {
  return [
    'separator',
    ...EXPORT_FORMATS.map(({ format, label }) => ({ label, icon: Download, onSelect: () => download({ kind: 'story' }, format) })),
    ...(story.next_chapter ? [] : [{ label: 'Start a new chapter', icon: SquarePlus, disabled: busy, onSelect: onChapter }]),
    { label: 'Clear the pages…', icon: Eraser, onSelect: onClear },
  ]
}

/** The Story styles as small pictures; Settings > General has the same choice. */
function StyleChoice() {
  const chat = useChatStyle()
  return <>
    <hr className="menu-sep" />
    <div className="menu-caption" id="story-style-caption">Story style</div>
    <div className="style-previews story-style-previews" role="group" aria-labelledby="story-style-caption">
      {STORY_STYLES.map((style) => (
        <button key={style.id} type="button" role="menuitemradio" aria-checked={chat.storyStyle === style.id} className="style-preview" onClick={() => void chat.save({ story_style: style.id })}>
          <Thumb rows={style.rows} /><span>{style.label}</span>
        </button>
      ))}
    </div>
  </>
}

/** A plan being played ends in one press, as in their chat (the primary tester, 1.6.1); on a phone (`small`) the
 * button is its picture alone. */
function LeavePlan({ plan, busy, onHome, small }: { plan: StoryPlan; busy: boolean; onHome: () => void; small?: boolean }) {
  const words = leavePlan(plan)
  return (
    <button type="button" className={small ? 'icon-button' : 'button story-leave'} aria-label={small ? words : undefined} title={small ? words : undefined} disabled={busy} onClick={onHome}>
      {words === 'Head home' ? <Home aria-hidden="true" /> : <Moon aria-hidden="true" />}{!small && words}
    </button>
  )
}

/** Everything about where the story is, in full. */
function Details({ scene, onMoving, onMap }: { scene: StoryScene; onMoving: () => void; onMap: () => void }) {
  return (
    <div className="story-scene">
      <p className="subtle">{sceneTime(scene.local_time)}{scene.weather ? ` · ${scene.weather}` : ''}</p>
      {!!scene.place.spots?.length && <p className="subtle">{spotsText(scene.place.spots)}</p>}
      <p>{aroundText(scene.around, scene.place.home, scene.place.host_name)}</p>
      <UsuallyHere key={scene.place.id} usually={scene.usually} />
      {scene.plan && <p className="story-plan">{planText(scene.plan)}</p>}
      {scene.plan?.storyline && <p>Part of a storyline.</p>}
      <div className="form-actions wrap">
        <button type="button" className="button" onClick={onMoving}>Go somewhere else…</button>
        <button type="button" className="button" onClick={onMap}><MapIcon aria-hidden="true" />Map</button>
      </div>
    </div>
  )
}

const USUALLY_SHOWN = 2

/** When the well-known people who come here are usually here, for the ones who are not here now: two of them, and
 * the rest at a press (Iris, 2026-12-22). */
function UsuallyHere({ usually }: { usually: StoryScene['usually'] }) {
  const [all, setAll] = useState(false)
  const lines = usuallyText(usually)
  const more = all ? 0 : lines.length - USUALLY_SHOWN
  return (<>
    {(more > 0 ? lines.slice(0, USUALLY_SHOWN) : lines).map((line) => <p key={line} className="subtle">{line}</p>)}
    {more > 0 && <p className="subtle">{more} more usually {more === 1 ? 'comes' : 'come'} here · <button type="button" className="text-button inline" onClick={() => setAll(true)}>Show</button></p>}
  </>)
}
