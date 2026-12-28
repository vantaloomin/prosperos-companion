import { Fragment, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode, type RefObject } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, HeartHandshake, Pencil, RotateCcw, Send } from 'lucide-react'
import { api, newId } from '../../api'
import type { View } from '../../companion'
import type { Story as StoryData, StoryChapter, StoryMessage, StoryPerson, StoryScene } from '../../types'
import { Loading, Notice } from '../../components/Feedback'
import { ErrorNotice } from '../../components/ErrorNotice'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { InfoTip } from '../../components/InfoTip'
import { TextArea } from '../../components/Fields'
import { AiNoticeLine, CrisisNote } from '../../components/Safety'
import { againLabel, chapterWhen, cutShort, goneFrom, latestLine, momentRequest, numbered, openingAction, openingPlace, openingText, toldAgain, tellings, writingText, stayLabel, type MomentRequest } from './storyText'
import { StoryBar } from './StoryBar'
import { useChatStyle } from '../conversation/useChatStyle'
import { useEraWords } from '../world/useEraWords'
import { say } from '../world/eraWords'
import { ChapterHeading, LineTime, NextChapter } from './StoryChapters'
import { Strangers } from './StoryStartOver'
import { usePagedScroll, useStayAtEnd, useStoryScroll } from './useStoryScroll'
import { AuthorsNote } from '../conversation/AuthorsNote'
import { fitAfterSend, setFolded, useMessageBox } from '../conversation/messageBox'
import { MessageBox } from '../conversation/MessageBoxControls'
import { useGroupLookStyles } from '../conversation/useTheirLook'
import { todayIso } from '../character/money'
import { KEEP_MOMENT, KeepMoment, KeptLine, type Kept } from './KeepMoment'
import { useMessageSheet, type Action } from '../conversation/useMessageSheet'
import { PageButton } from '../conversation/TurnView'
import { WeatherBand } from '../conversation/WeatherBand'
import { useShownWeather } from '../conversation/useChatWeather'
import { useWeatherSound } from '../conversation/useWeatherSound'

const STORY_KEY = ['story']
/** While a sent line waits, the story is read again this often: the narrator's reply shows before a companion's. */
const WAITING_MS = 1500
/** A line the user sent that is still being answered. */
interface Pending { text: string; clientId: string }
const OUT_OF_STORY = 'To step out of the story, start a message with OOC: or wrap it in ((double parentheses)).'

function failed(failure: unknown): string {
  return failure instanceof Error ? failure.message : 'That did not work. Try again.'
}

/** Each companion's name in their own colour, as in their chats (Their look). */
function useNameLooks(section: RefObject<HTMLElement | null>, story?: StoryData) {
  return useGroupLookStyles(section, (story?.companions ?? []).map((companion) => ({ companion_id: companion.id })))
}

/** The weather where the story is, at the edges of the page and as sound: the world's, not the narrator's words. */
function useStoryWeather(story?: StoryData) {
  const weather = useShownWeather(story?.scene.sky)
  useWeatherSound(weather)
  return weather
}

/** Keeping a reply as a shared moment (KeepMoment.tsx): its window, and the line that says who will remember it, until
 * the story goes on. */
function useKeepMoments(story?: StoryData) {
  const [keeping, setKeeping] = useState<MomentRequest | null>(null)
  const [kept, setKept] = useState<Kept | null>(null)
  const keep: Keep = (line) => {
    const request = momentRequest(line, story?.companions ?? [], todayIso())
    return request ? () => { setKept(null); setKeeping(request) } : undefined
  }
  return {
    keep, clear: () => setKept(null),
    said: <div aria-live="polite">{kept && <KeptLine kept={kept} onUndone={() => setKept(null)} />}</div>,
    dialog: keeping && <KeepMoment request={keeping} onClose={() => setKeeping(null)} onKept={(made) => { setKeeping(null); setKept(made) }} />,
  }
}

/** Story: the user's own story around the cities, told by a narrator. A companion who is where the story is at
 * that hour is in the scene and answers in their own lines (companion/story_cast.py). */
export function Story({ go }: { go: (view: View) => void }) {
  const [pending, setPending] = useState<Pending | null>(null)
  const story = useQuery({ queryKey: STORY_KEY, queryFn: () => api<StoryData>('/story'), refetchInterval: pending ? WAITING_MS : false })
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const section = useRef<HTMLElement>(null)
  const { storyStyle } = useChatStyle()
  const [editing, setEditing] = useState<StoryMessage | null>(null)
  const moments = useKeepMoments(story.data)
  const lookFor = useNameLooks(section, story.data)
  const weather = useStoryWeather(story.data)
  if (story.isPending) return <Loading label="Opening your story" />
  if (story.isError) return <ErrorNotice error={story.error} />
  const update = (data: StoryData) => client.setQueryData(STORY_KEY, data)
  const run = async (sent: Pending | null, request: () => Promise<unknown>) => {
    setPending(sent)
    setBusy(true)
    moments.clear()
    setError('')
    try { await request() } catch (failure) { setError(failed(failure)) }
    finally { await client.invalidateQueries({ queryKey: STORY_KEY }); setPending(null); setBusy(false) }
  }
  const send = (text: string) => { const clientId = newId(); return run({ text, clientId }, () => api('/story/messages', { text, client_id: clientId })) }
  const find = (key: string) => api<StoryData>('/story/find', { key }).then(update)
  /** The latest line answered again: its reply told again in its place, or with `text` the line said differently
   * (companion/story_again.py). The replies told before go at once; the new ones arrive one speaker at a time. */
  const again = (line: StoryMessage, text?: string) => {
    update({ ...story.data, messages: toldAgain(story.data.messages, line, text) })
    return run({ text: '', clientId: line.client_id ?? '' }, () => text ? api(`/story/messages/${line.id}`, { text }, 'PUT') : api('/story/retry', {}))
  }
  /** The pager under the newest reply: another telling of it is the one in the story, back as it was. Nothing is
   * written and nothing waits, so the row stays where it is and the arrows keep the keyboard's place. */
  const page = async (version: number) => {
    setError('')
    try { update(await api<StoryData>('/story/retry/version', { version })) }
    catch (failure) { setError(failed(failure)); await client.invalidateQueries({ queryKey: STORY_KEY }) }
  }
  /** The narrator's reply or a companion's line in the user's wording, in place: nothing is written again, and the
   * page stays where it is, since the line may be far up the story. */
  const reword = async (line: StoryMessage, text: string) => {
    update({ ...story.data, messages: story.data.messages.map((message) => (message.id === line.id ? { ...message, text } : message)) })
    setError('')
    try { await api(`/story/messages/${line.id}`, { text }, 'PUT') } catch (failure) { setError(failed(failure)) }
    finally { await client.invalidateQueries({ queryKey: STORY_KEY }) }
  }
  /** Start a new chapter of the same story, or take that back: nothing is cleared (companion/story_chapters.py). */
  const chapter = (method: 'POST' | 'DELETE') => run(null, () => api<StoryData>('/story/chapter', undefined, method).then(update))
  /** Start over with people met (strangers again), or with no keys take that back (companion/story_forget.py). */
  const startOver = (keys?: string[]) => run(null, () => api<StoryData>('/story/forget', keys && { keys }, keys ? 'POST' : 'DELETE').then(update))
  /** Clear the pages; everyone met stays, apart from anyone the user picked to start over with as they go. */
  const clear = (keys: string[]) => run(null, async () => {
    const cleared = await api<StoryData>('/story', undefined, 'DELETE')
    update(keys.length ? await api<StoryData>('/story/forget', { keys }) : cleared)
  })
  const main = story.data.companions.find((companion) => companion.main)
  /** The first-open button: go to the companion when they are somewhere else the story can go, then say the first line.
   * A plan under way takes no line from the user: the button goes to it, or starts its scene. */
  const start = () => {
    const action = openingAction(main, story.data.scene.plan)
    const clientId = newId()
    if (action.begin) return run({ text: '', clientId }, () => api('/story/begin', { client_id: clientId }))
    if (!action.line) return run(null, () => find(action.find ?? ''))
    return run({ text: action.line, clientId }, async () => {
      if (action.find) await find(action.find)
      await api('/story/messages', { text: action.line, client_id: clientId })
    })
  }
  return (
    <section ref={section} className={`story story-${storyStyle}`} aria-labelledby="story-heading">
      <StoryBar story={story.data} busy={busy} go={go} onMove={(body) => run(null, () => api<StoryData>('/story/scene', body, 'PUT').then(update))}
        onHome={() => void run(null, () => api<StoryData>('/story/plan/home', {}).then(update))}
        onFind={(key) => void run(null, () => find(key))} onSay={(line) => void send(line)}
        onPart={(id) => void run(null, () => api<StoryData>('/story/part', { companion_id: id }).then(update))}
        onChapter={() => void chapter('POST')} onClear={clear} />
      <WeatherBand weather={weather} />
      {!story.data.ready && <div className="story-notice"><Notice action={<button type="button" className="text-button" onClick={() => go('settings/models')}>Open Models</button>}>
        Add a text model in Settings &gt; Models to tell the story.</Notice></div>}
      <StoryLog style={storyStyle} top={<><AiNoticeLine /><Opening at="top" story={story.data} busy={busy} onStart={() => void start()} /></>} messages={story.data.messages} pending={pending} companions={story.data.scene.companions} lookFor={lookFor}
        chapters={story.data.chapters} next={pending ? null : story.data.next_chapter} onUndo={() => void chapter('DELETE')}
        people={story.data.people} onStartOver={startOver}
        stay={pending ? null : story.data.scene.stay} onStay={() => void run(null, () => api<StoryData>('/story/stay', {}).then(update))}
        busy={busy} onAgain={(line) => void again(line)} onPage={(version) => void page(version)} onEdit={(line) => { if (!busy) setEditing(line) }} onMoment={moments.keep} onModels={() => go('settings/models')} />
      <Opening at="bottom" story={story.data} busy={busy} onStart={() => void start()} />
      <Strangers people={story.data.forgotten} busy={busy} onUndo={() => void startOver()} />
      {error && <div className="story-notice"><Notice tone="error">{error}</Notice></div>}
      {moments.said}
      <StoryComposer busy={busy} onSend={(text) => void send(text)} />
      {moments.dialog}
      {editing && <EditLine line={editing} onClose={() => setEditing(null)} onSave={(text) => { setEditing(null); void (editing.role === 'user' ? again(editing, text) : reword(editing, text)) }} />}
    </section>
  )
}

/** A story with nothing in it yet: what it is in one line and one way in. The button says the first line for the
 * user (none when a plan is under way); the box below takes any other. Without a model the notice above says what is needed instead. A plan under way
 * here (companion/story_plans.py) opens the same way under the lines that say who came, until something is said. */
function Opening({ at, story, busy, onStart }: { at: 'top' | 'bottom'; story: StoryData; busy: boolean; onStart: () => void }) {
  if (busy || openingPlace(story) !== at) return null
  const companion = story.companions.find((item) => item.main)
  const text = openingText(story.scene, companion)
  return (
    <div className="story-opening">
      {text && <p>{text}</p>}
      {story.ready && <button type="button" className="button primary" onClick={onStart}>{openingAction(companion, story.scene.plan).label}</button>}
    </div>
  )
}

interface LogProps {
  messages: StoryMessage[]; pending: Pending | null; companions: { id: string; name: string }[]
  lookFor: (companionId: string | null) => CSSProperties | undefined
  /** Above the first line: that the characters are AI, as in chats, and the way into an empty story. */
  top: ReactNode
  style: string
  /** The chapters the lines are in, and the one waiting for its first line (companion/story_chapters.py). */
  chapters: StoryChapter[]; next: StoryChapter | null; onUndo: () => void  // `next` is null while a line is being answered.
  /** Where a chapter ends, the user can start over with people they met (StoryStartOver.tsx). */
  people: StoryPerson[]; onStartOver: (keys: string[]) => Promise<unknown>
  /** Under the newest reply (companion/story_again.py): told again, another telling paged to, a line edited. */
  busy: boolean; onAgain: (line: StoryMessage) => void; onPage: (version: number) => void; onEdit: (line: StoryMessage) => void
  /** Keeps a reply as a shared moment, for the replies that can be (storyText.ts `momentRequest`). */
  onMoment: Keep
  /** Taking back where the latest lines took the story (storyText.ts `stayLabel`). */
  stay: StoryScene['stay']; onStay: () => void
  /** Opens Settings > Models, where "Longest reply" is, from the note on a reply that was cut short. */
  onModels: () => void
}

function StoryLog({ messages, pending, companions, lookFor, chapters, next, onUndo, people, onStartOver, top, style, busy, onAgain, onPage, onEdit, onMoment, stay, onStay, onModels }: LogProps) {
  const end = useRef<HTMLDivElement>(null)
  const line = busy ? null : latestLine(messages)
  // Again once the replies are all in: Another reply and Edit your line show under them then. And when another
  // telling is paged to, so the pager stays where it was; one too long to fit then opens at its first line.
  useStoryScroll(end, messages.length, pending ?? `${next?.number ?? ''}:${line ? `answered ${line.version}` : ''}`)
  usePagedScroll(end, line)
  useStayAtEnd(end, style)
  return (
    <div className="story-log" aria-live="polite">
      {top}
      <StoryLines messages={messages} chapters={chapters} headed={numbered(chapters, next)} lookFor={lookFor} onEdit={onEdit} onMoment={onMoment} stay={busy ? null : stay} onStay={onStay} />
      {line && <LatestActions messages={messages} line={line} onAgain={onAgain} onPage={onPage} onEdit={onEdit} onModels={onModels} />}
      {next && <NextChapter chapter={next} people={people} onUndo={onUndo} onStartOver={onStartOver} />}
      {pending && <Writing messages={messages} pending={pending} companions={companions} />}
      <div ref={end} />
    </div>
  )
}

/** While a line is answered. The sent line shows from here until the story read again has it; its replies then
 * arrive one speaker at a time. */
function Writing({ messages, pending, companions }: { messages: StoryMessage[]; pending: Pending; companions: { id: string; name: string }[] }) {
  const saved = messages.some((message) => message.client_id === pending.clientId)
  return <>{!saved && pending.text && <div className="story-mine"><p className="story-user">{pending.text}</p></div>}<p className="subtle">{writingText(messages, pending.clientId, companions)}</p></>
}

/** Under the story's newest reply, as under a chat's: the reply told again in its place (Try again when one failed or
 * never came), and the line it answers said differently. A story has one course, so only the latest line has them,
 * and only until the story goes on. A line the app said to start a plan's scene is not the user's to change. After
 * Another reply, the pager goes through every telling so far, as a chat reply's does, and the one showing is the
 * one the story goes on from when the next line is sent. A reply the service cut
 * short at the reply limit says so here, before the buttons, and only while it is the newest (Iris, 1.5.2): nothing
 * failed, so it is a quiet line, and the reply above already ends on a full sentence. */
function LatestActions({ messages, line, onAgain, onPage, onEdit, onModels }: Pick<LogProps, 'messages' | 'onAgain' | 'onPage' | 'onEdit' | 'onModels'> & { line: StoryMessage }) {
  const cut = cutShort(messages, line)
  const told = tellings(line)
  // Pressing one must not take the cursor out of the message box: on a phone the tab bar comes back when it does,
  // everything moves up under the finger, and the tap lands on nothing.
  return (
    <div className="turn-actions story-actions" onMouseDown={(event) => event.preventDefault()}>
      {cut && <p className="subtle story-cut">{cut} <a className="text-button inline" href="#settings/models" onClick={(event) => { event.preventDefault(); onModels() }}>longest reply limit</a></p>}
      {told && (
        <span className="pager" role="group" aria-label="Reply versions">
          <PageButton label="Previous version" step={-1} disabled={told[0] === 0} onPage={(step) => onPage(told[0] + step)}><ChevronLeft aria-hidden="true" /></PageButton>
          <span><span className="visually-hidden">Telling </span>{told[0] + 1} of {told[1]}</span>
          <PageButton label="Next version" step={1} disabled={told[0] === told[1] - 1} onPage={(step) => onPage(told[0] + step)}><ChevronRight aria-hidden="true" /></PageButton>
        </span>
      )}
      <button type="button" className="text-button" onClick={() => onAgain(line)}><RotateCcw aria-hidden="true" />{againLabel(messages, line)}</button>
      {!line.hidden && <button type="button" className="text-button" onClick={() => onEdit(line)}><Pencil aria-hidden="true" />Edit your line</button>}
    </div>
  )
}

/** What the edit dialog says for a line: the user's own latest line is answered anew, a reply is reworded in place. */
function editWords(line: StoryMessage): { title: string; label: string; hint: string } {
  if (line.role === 'user') return { title: 'Edit your line', label: 'What you do or say', hint: 'The reply is written again from your new words.' }
  const whose = line.role === 'companion' ? `${line.name}'s line` : "the narrator's reply"
  return { title: `Edit ${whose}`, label: `${whose.charAt(0).toUpperCase()}${whose.slice(1)}`, hint: 'The story goes on from the new wording.' }
}

/** Edit on a line of the story (companion/story_again.py): the user's latest line, said differently, or the
 * narrator's reply or a companion's line in the user's wording. */
function EditLine({ line, onClose, onSave }: { line: StoryMessage; onClose: () => void; onSave: (text: string) => void }) {
  const [text, setText] = useState(line.text)
  const changed = !!text.trim() && text.trim() !== line.text
  const words = editWords(line)
  return (
    <ConfirmDialog wide title={words.title} onClose={onClose} actions={<>
      <button type="button" className="button" onClick={onClose}>Cancel</button>
      <button type="button" className="button primary" disabled={!changed} onClick={() => onSave(text.trim())}>Save</button>
    </>}>
      <TextArea label={words.label} labelHidden value={text} onChange={setText} rows={line.role === 'user' ? 6 : 14} maxLength={40000} hint={words.hint} />
    </ConfirmDialog>
  )
}

/** The lines in their chapters: a chapter's heading stands above its first line (companion/story_chapters.py),
 * once the story has more than one (`headed`). */
function StoryLines({ messages, chapters, headed, lookFor, stay, onStay, ...rest }: Pick<LogProps, 'messages' | 'chapters' | 'lookFor' | 'onEdit' | 'onMoment' | 'stay' | 'onStay'> & { headed: boolean }) {
  return <>{messages.map((message, index) => {
    const chapter = chapters.find((item) => item.number === message.chapter)
    return <Fragment key={message.id}>
      {headed && chapter && messages[index - 1]?.chapter !== message.chapter && <ChapterHeading chapter={chapter} />}
      {message.role === 'scene' || message.role === 'cast'
        ? <MoveLine message={message} time={<LineTime at={message.local_time} began={chapter?.local_time} />} stay={stayLabel(message, stay)} onStay={onStay} />
        : <StoryLine message={message} began={chapter?.local_time} look={message.speaker ? lookFor(message.speaker) : undefined} {...rest} />}
    </Fragment>
  })}</>
}

/** One of the app's own lines: an arrival, or who came and went. When a companion leaves, the line offers their
 * chat: the two of them are apart again. When what was just written took the user somewhere, the line offers the way
 * back to where they were, for when they did not mean to go (`stay`). */
function MoveLine({ message, time, stay, onStay }: { message: StoryMessage; time: ReactNode; stay: string | null; onStay: () => void }) {
  const words = useEraWords()
  const gone = goneFrom(message)
  // The last word keeps the time beside it, so "· 12:09 PM" never sits on a line by itself (Iris, PR #690).
  const at = message.text.lastIndexOf(' ')
  return <p className="story-move">{message.text.slice(0, at + 1)}<span className="story-keep">{message.text.slice(at + 1)} {time}</span>{gone && <> · <a className="text-button inline" href={`#chat/${gone}`}>{say(words, 'message_to', message.name ?? '')}</a></>}{stay && <> · <button type="button" className="text-button inline" onClick={onStay}>{stay}</button></>}</p>
}

function StoryLine({ message, began, look, onEdit, onMoment }: { message: StoryMessage; began?: string; look?: CSSProperties; onEdit: (line: StoryMessage) => void; onMoment: Keep }) {
  const time = <LineTime at={message.local_time} began={began} />
  if (message.hidden) return null
  if (message.role === 'user') return <><div className="story-mine"><p className="story-user">{message.text}</p>{time}</div>{message.crisis_help && <CrisisNote />}</>
  if (message.status === 'failed') return <Notice tone="error">{message.role === 'companion' ? `${message.name} could not answer` : 'The narrator could not go on'}: {message.error}</Notice>
  return <StoryReply message={message} look={look} onEdit={onEdit} onMoment={onMoment(message)} />
}

/** What keeps a reply as a shared moment, or nothing for a reply that cannot be kept. */
type Keep = (line: StoryMessage) => (() => void) | undefined

/** The narrator's reply, or a companion's own line under their name (their character wrote it, not the narrator).
 * Either can be reworded, and kept as a shared moment when there is someone to keep it for: the two show on it with
 * a mouse or the keyboard, and on a touch screen it is pressed and held for its sheet, as a chat's messages are
 * (useMessageSheet.tsx). */
function StoryReply({ message, look, onEdit, onMoment }: { message: StoryMessage; look?: CSSProperties; onEdit: (line: StoryMessage) => void; onMoment?: () => void }) {
  // A reply shows no time of its own: it comes moments after the line above it. Pointing at it says when.
  const when = chapterWhen(message.local_time)
  const actions: Action<StoryMessage>[] = [['Edit', <Pencil key="icon" aria-hidden="true" />, onEdit]]
  if (onMoment) actions.push([KEEP_MOMENT, <HeartHandshake key="icon" aria-hidden="true" />, onMoment])
  const sheet = useMessageSheet(message, actions)
  const said = message.role === 'companion'
  const parts = message.text.split(/\n{2,}/).map((part, index) => <p key={index}>{part}</p>)
  return (
    <div className={`story-reply ${said ? `story-said${look ? ' their-name' : ''}` : 'story-narration'}${sheet.pressing ? ' pressing' : ''}`} style={look} title={when} data-answers={message.reply_to ?? undefined} {...sheet.press}>
      {said && <p className="story-speaker">{message.name}</p>}
      {parts}
      <span className="story-tools"><button type="button" className="text-button" onClick={() => onEdit(message)}><Pencil aria-hidden="true" />Edit<span className="visually-hidden"> {said ? `${message.name}'s line` : "the narrator's reply"}</span></button>{onMoment && <button type="button" className="text-button" onClick={onMoment}><HeartHandshake aria-hidden="true" />{KEEP_MOMENT}</button>}</span>
      {sheet.sheet}
    </div>
  )
}

function StoryComposer({ busy, onSend }: { busy: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState('')
  const { text: box, folded } = useMessageBox(text)
  const submit = () => { if (text.trim() && !busy) { onSend(text.trim()); setText(''); fitAfterSend() } }
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); submit() }
  }
  return (
    <form className="composer story-composer" onSubmit={(event) => { event.preventDefault(); submit() }}>
      <AuthorsNote chat="story" story />
      <label className="visually-hidden" htmlFor="story-text">What you do or say</label>
      <MessageBox text={box} folded={folded}>
        <textarea ref={box} id="story-text" rows={2} value={text} maxLength={40000} placeholder="What do you do or say?" onFocus={() => setFolded(false)}
          onChange={(event) => setText(event.target.value)} onKeyDown={onKeyDown} />
      </MessageBox>
      <InfoTip id="story-tip" label="the story" above text={`Enter sends, Shift+Enter adds a new line. ${OUT_OF_STORY}`} />
      {/* Keeps focus in the box: on a phone, leaving it brings the tab bar back and moves Send away before the tap lands. */}
      <button type="submit" className="button primary" onMouseDown={(event) => event.preventDefault()} disabled={busy || !text.trim()}><Send aria-hidden="true" />Send</button>
    </form>
  )
}
