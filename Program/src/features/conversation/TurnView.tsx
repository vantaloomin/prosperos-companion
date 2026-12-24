import { appNow, realDelay } from '../../appTime.ts'
import { actionParts } from './actionText'
import { memo, useContext, useEffect, useState, type ContextType, type ReactNode } from 'react'
import { AlertCircle, BookmarkPlus, BookmarkX, ChevronLeft, ChevronRight, Ellipsis, GitBranch, HeartHandshake, Info, Lightbulb, Pencil, Pin, PinOff, RefreshCw, RotateCcw, Shuffle, Trash2 } from 'lucide-react'
import type { Message } from '../../types'
import { ChatPhoto } from './ChatPhoto'
import { usePhotoEdit, type PhotoEdit } from './usePhotoEdit'
import { VoiceNote } from './VoiceNote'
import { Stamp } from '../../components/Stamp'
import { Menu } from '../../components/Menu'
import { CrisisNote } from '../../components/Safety'
import { sidecar } from '../sidecar/store'
import { useMessageSheet, type Act, type Action } from './useMessageSheet'
import { lastHeld, shownAt, waitsUntilLater } from './held'
import { LinkNotes } from './LinkNotes'
import { SentPictures } from './SentPictures'
import { usePortrait } from './portrait'
import { defaultVersion, leadVersions, rerollable, sceneRemover, shownAttempt, statusDetail, unfinished, type Turn } from './turns'
import { pinnedIn, VoiceActions } from './voicePins'
import { alternatives, MIX, useModelSwitch } from '../settings/models/useModelSwitch'

interface Props {
  turn: Turn
  name: string
  live: Record<string, string>
  isLatest: boolean
  busy: boolean
  /** Another reply to the user's message, or to the full reply after a holding text (its id). `profileId`: this one
   * reply from that profile (Try with … while the Mix is on). */
  onRetry: (messageId: string, profileId?: string) => void
  /** Paged to an earlier finished version: the conversation goes on from it (companion/reply_versions.py). */
  onChoose: (message: Message) => void
  onRemember: (message: Message) => void
  onDecline: (message: Message) => void
  /** Your message: Edit from here (a new timeline). Their reply: new wording in place. */
  onEdit: (message: Message) => void
  /** A new timeline with everything up to and including this message, yours or theirs. */
  onBranch: (message: Message) => void
  /** Keep this message, yours or theirs, as a shared moment (it counts toward closeness). */
  onMoment: (message: Message) => void
  /** Take out the moment the world dropped in after this message of the user's (companion/life/out_moments.py). */
  onRemoveScene: (message: Message) => void
  /** Their texting style sends short bursts: each paragraph is its own bubble. */
  bursts: boolean
  /** A message found by search: shown even when it is not the default attempt, and marked. */
  highlight?: string | null
  /** The last turn of the chat. When it holds only the companion's messages, their last one takes Another reply if it
   * can have versions (`rerollable` in turns.ts); when it is the user's, it says Delivered while the reply waits. */
  newest?: boolean
  /** On the newest message of the user's: the full reply sent after the holding text, once there is one. Another reply
   * moves onto it when it shows. */
  followUp?: Message
}

function Paragraphs({ text, bursts = false }: { text: string; bursts?: boolean }) {
  return <>{text.split(/\n{2,}/).map((part, index) => <p key={index} className={bursts ? 'burst' : undefined}><Actions text={part} /></p>)}</>
}

/** "*He grins.*" as the action itself, in italics, without the asterisks (actionText.ts). */
function Actions({ text }: { text: string }) {
  return <>{actionParts(text).map((part, index) => part.action ? <em key={index} className="msg-action">{part.text}</em> : part.text)}</>
}

/** Memoized: while a reply streams, only the turn it belongs to re-renders, however long the transcript. */
export const TurnView = memo(function TurnView({ turn, name, live, isLatest, busy, onRetry, onChoose, onRemember, onDecline, onEdit, onBranch, onMoment, onRemoveScene, bursts, highlight, newest, followUp }: Props) {
  const [chosen, setChosen] = useState<string | null>(null)
  const [switched, setSwitched] = useState<string | null>(null)
  const shown = shownAttempt(turn, isLatest, chosen, highlight)
  const index = shown ? turn.attempts.indexOf(shown) : -1
  const again = (at: number) => !!newest && !turn.user && at === turn.leads.length - 1 && rerollable(turn.leads[at])
  const tools = { onRemember, onEdit, onBranch, onMoment }
  return (
    <>
      {turn.leads.map((lead, at) => (
        <LeadView key={lead.id} versions={leadVersions(turn, lead)} name={name} live={live} highlight={highlight} tools={tools} bursts={bursts} onChoose={onChoose}
          again={again(at) ? { onRetry, onSwitched: setSwitched } : undefined} />
      ))}
      <TurnUser turn={turn} name={name} highlight={highlight} onRemember={onRemember} onDecline={onDecline} onEdit={onEdit} onBranch={onBranch} onMoment={onMoment} />
      {turn.user?.crisis_help && <CrisisNote />}
      <SceneLine message={turn.user} />
      {shown && (
        <Reply message={shown} found={highlight === shown.id} name={name} text={live[shown.id] ?? shown.text} position={turn.attempts.length > 1 ? [index, turn.attempts.length] : null}
          onPage={(step) => setChosen(choose(turn.attempts[index + step], onChoose))} onRemember={onRemember} onEdit={onEdit} onBranch={onBranch} onMoment={onMoment} bursts={bursts}
          scene={sceneRemover(turn, busy, onRemoveScene)} />
      )}
      <Delivered reply={shown} last={newest} />
      {!busy && <TurnRetry turn={turn} isLatest={isLatest} shown={shown} followUp={followUp} onSwitched={setSwitched} onRetry={(id, profileId) => { setChosen(null); onRetry(id, profileId) }} />}
      <SwitchedNote name={switched} show={isLatest && shown?.status !== 'complete'} />
    </>
  )
})

/** What happened around the two of them just then (companion/life/out_moments.py): a line of the scene between the
 * user's message and the reply that reacts to it. No speaker, no chrome, nothing to tap; plain text to a screen reader
 * (Iris, 2026-11-03). */
function SceneLine({ message }: { message: Message | null }) {
  if (!message?.moment || message.redacted) return null
  return <p className="group-note scene-line" role="note">{message.moment.text}</p>
}

/** After Try with: which model answers in chat now. Gone once a reply comes through (Iris). */
function SwitchedNote({ name, show }: { name: string | null; show: boolean }) {
  if (!name || !show) return null
  return <p className="turn-note" role="status">{name} answers in chat now. Switch back under More.</p>
}

/** The version paged to. A finished one that is not the active one becomes it, so it stays once the conversation
 * moves on and the next reply is written from it. */
function choose(version: Message | undefined, onChoose: (message: Message) => void): string | null {
  if (version?.status === 'complete' && !version.active) onChoose(version)
  return version?.id ?? null
}

/** Under your newest message while their reply waits to be read or shown, and nothing of it has shown: it got there, as
 * a phone says of any text. Never that they are away, why, or when they answer. */
function Delivered({ reply, last }: { reply: Message | null; last?: boolean }) {
  const unseen = useHeld(reply ?? undefined)
  return last && unseen ? <p className="turn-note delivered">Delivered</p> : null
}

/** Another reply or Retry under the newest message. Nothing while their reply waits to be read or shown: nothing went
 * wrong, they just haven't got back to you yet (Delivered says so). Once the full reply after a holding text shows, it moves onto that. */
function TurnRetry({ turn, isLatest, shown, followUp, onRetry, onSwitched }: { turn: Turn; isLatest: boolean; shown: Message | null; followUp?: Message; onRetry: (userId: string, profileId?: string) => void; onSwitched: (name: string) => void }) {
  const waiting = useHeld(lastHeld(turn.attempts))
  const followUpWaiting = useHeld(followUp)
  if (waiting || (followUp && !followUpWaiting)) return null
  if (isLatest && turn.user) return <RetryAction label={shown?.status === 'complete' ? 'Another reply' : 'Retry'} failed={shown?.status === 'failed'} onSwitched={onSwitched} onRetry={(profileId) => onRetry(turn.user!.id, profileId)} />
  return null
}

function RetryAction({ label, failed = false, onRetry, onSwitched }: { label: string; failed?: boolean; onRetry: (profileId?: string) => void; onSwitched?: (name: string) => void }) {
  return (
    <div className="turn-actions" onMouseDown={(event) => event.preventDefault()}>
      <button type="button" className="text-button" onClick={() => onRetry()}><RotateCcw aria-hidden="true" />{label}</button>
      {failed && onSwitched && <TryAnotherModel onRetry={onRetry} onSwitched={onSwitched} />}
    </div>
  )
}

/** After a failed reply: try again with another saved model. With the Mix off it then answers in chat (switch back
 * under More); with the Mix on only this reply uses it and the Mix stays as it is (Iris). */
function TryAnotherModel({ onRetry, onSwitched }: { onRetry: (profileId?: string) => void; onSwitched: (name: string) => void }) {
  const models = useModelSwitch()
  const tryWith = async (profile: { id: string; name: string }) => {
    if (models.current === MIX) return onRetry(profile.id)
    try { await models.choose(profile.id); onSwitched(profile.name); onRetry() } catch { /* Retry stays offered. */ }
  }
  return <>{alternatives(models.others).map((profile) => <button key={profile.id} type="button" className="text-button" onClick={() => void tryWith(profile)}><Shuffle aria-hidden="true" />Try with {profile.name}</button>)}</>
}

type LeadTools = Pick<ReplyProps, 'onRemember' | 'onEdit' | 'onBranch' | 'onMoment'>

/** A message the companion sent without a message of the user's to answer: one they sent first, or the full reply
 * after a holding text. Either pages through its versions like a reply, and while it is the newest message it
 * takes Another reply, or Retry when it failed (`again`). */
function LeadView({ versions, name, live, highlight, tools, bursts, onChoose, again }: { versions: Message[]; name: string; live: Record<string, string>; highlight?: string | null; tools: LeadTools; bursts: boolean; onChoose: (message: Message) => void; again?: { onRetry: (messageId: string, profileId?: string) => void; onSwitched: (name: string) => void } }) {
  const [chosen, setChosen] = useState<string | null>(null)
  const pick = (id?: string | null) => (id ? versions.find((version) => version.id === id) : undefined)
  const shown = pick(chosen) ?? pick(highlight) ?? defaultVersion(versions, !!again)!
  const index = versions.indexOf(shown)
  const writing = versions.some((version) => version.status === 'streaming')
  const waiting = useHeld(shown)
  return (
    <>
      <Reply message={shown} found={highlight === shown.id} name={name} text={live[shown.id] ?? shown.text} position={versions.length > 1 ? [index, versions.length] : null}
        onPage={(step) => setChosen(choose(versions[index + step], onChoose))} {...tools} bursts={bursts} />
      {again && !writing && !waiting && (
        <RetryAction label={shown.status === 'complete' ? 'Another reply' : 'Retry'} failed={shown.status === 'failed'} onSwitched={again.onSwitched}
          onRetry={(profileId) => { setChosen(null); again.onRetry(versions[0].id, profileId) }} />
      )}
    </>
  )
}

function TurnUser({ turn, name, highlight, onRemember, onDecline, onEdit, onBranch, onMoment }: { turn: Turn; name: string; highlight?: string | null; onRemember: Act; onDecline: Act; onEdit: Act; onBranch: Act; onMoment: Act }) {
  if (!turn.user) return null
  return <UserMessage message={turn.user} name={name} found={highlight === turn.user.id} settled={turn.attempts.map((item) => item.status).join()} onRemember={onRemember} onDecline={onDecline} onEdit={onEdit} onBranch={onBranch} onMoment={onMoment} />
}

/** The two used most, as icons beside the ⋯. */
const QUICK = ['Remember this', 'Edit']

/** A message's actions: with a mouse, two icons and a ⋯ menu with all of them in words, shown on hover or focus. The ⋯
 * is the keyboard's one stop per message. On a touch screen the message is pressed and held instead (MessageSheet.tsx);
 * the hidden button here opens the same sheet for keyboards and screen readers. */
function MessageActions({ message, actions, onSheet, children }: { message: Message; actions: Action[]; onSheet: () => void; children?: ReactNode }) {
  return (
    <span className="message-actions">
      {actions.length > 0 && <>
        <button type="button" className="text-button message-more" onClick={onSheet}><Ellipsis aria-hidden="true" /><span className="visually-hidden">Message actions</span></button>
        <span className="message-tools">
          {actions.filter(([label]) => QUICK.includes(label)).map(([label, icon, action]) => <button key={label} type="button" className="icon-button" tabIndex={-1} title={label} aria-label={label} onClick={() => action(message)}>{icon}</button>)}
          <Menu label="Message actions" icon={Ellipsis} inScroll items={actions.map(([label, glyph, action, danger]) => ({ label, glyph, danger: !!danger, onSelect: () => action(message) }))} />
        </span>
      </>}
      {children}
    </span>
  )
}

function UserMessage({ message, name, found, settled, onRemember, onDecline, onEdit, onBranch, onMoment }: { message: Message; name: string; found: boolean; settled: string; onRemember: Act; onDecline: Act; onEdit: Act; onBranch: Act; onMoment: Act }) {
  const actions: Action[] = message.redacted ? [] : [
    ['Remember this', <BookmarkPlus key="icon" aria-hidden="true" />, onRemember],
    [MOMENT, <HeartHandshake key="icon" aria-hidden="true" />, onMoment],
    ["Don't remember this", <BookmarkX key="icon" aria-hidden="true" />, onDecline],
    ['Edit', <Pencil key="icon" aria-hidden="true" />, onEdit],
    ['Branch from here', <GitBranch key="icon" aria-hidden="true" />, onBranch],
  ]
  const sheet = useMessageSheet(message, actions)
  return (
    <article id={`message-${message.id}`} className={classes('message message-user', { found, pressing: sheet.pressing })} aria-label="You" tabIndex={found ? -1 : undefined} {...sheet.press}>
      <Avatar name="You" />
      <header>
        <Stamp value={message.created_at} clock className="stamp-lead" />
        <span className="speaker">You</span>
        <MessageActions message={message} actions={sheet.actions} onSheet={sheet.open}><Stamp value={message.created_at} /></MessageActions>
      </header>
      <div className="prose">{message.redacted ? <p className="subtle">This message was deleted.</p> : <Paragraphs text={message.text} />}</div>
      {!message.redacted && <SentPictures message={message} name={name} />}
      <LinkNotes message={message} settled={settled} />
      {sheet.sheet}
    </article>
  )
}

interface ReplyProps {
  message: Message; found: boolean; name: string; text: string; position: [number, number] | null; onPage: (step: number) => void; onRemember: Act; onEdit: Act; onBranch: Act; onMoment: Act; bursts: boolean
  /** The reply answers a message a moment followed: takes the moment out, from the reply's menu. */
  scene?: () => void
}

function Reply({ message, found, name, text, position, onPage, onRemember, onEdit, onBranch, onMoment, bursts, scene }: ReplyProps) {
  const note = statusDetail(message)
  const held = useHeld(message)
  // A reply being written while they are away stays out of sight: no typing dots.
  const streaming = message.status === 'streaming' && !held
  const own = withVoice(replyActions(message, streaming, { onRemember, onEdit, onBranch, onMoment }), message, useContext(VoiceActions))
  const away = sceneActions(message, streaming, scene)
  const edit = usePhotoEdit(message.id, message.photo)
  // New picture comes first, and Remove picture last, as taking something away does on iOS and Android.
  const [reroll, remove] = photoActions(edit)
  const sheet = useMessageSheet(message, [...reroll, ...(message.status === 'complete' && own.length
    ? [...own, ['Ask the sidecar', <Lightbulb key="icon" aria-hidden="true" />, (item: Message) => sidecar.ask(item)] as Action] : own), ...away, ...remove],
  edit.thumbnail)
  // Until they get back to the user there is nothing to see; a holding text they sent meanwhile is its own message.
  if (held) return null
  return (
    <article id={`message-${message.id}`} className={classes('message message-companion', { inactive: !message.active, found, pressing: sheet.pressing })} aria-label={name} aria-busy={streaming} tabIndex={found ? -1 : undefined} {...sheet.press}>
      <Avatar name={name} companion />
      <header>
        <Stamp value={shownAt(message)} clock className="stamp-lead" />
        <span className="speaker">{name}</span>
        <ReplyTools message={message} position={position} onPage={onPage} actions={sheet.actions} onSheet={sheet.open} />
      </header>
      {message.voice && !message.redacted ? <VoiceNote note={message.voice} text={message.text} name={name} at={message.completed_at} /> : <ReplyBody text={text} streaming={streaming} bursts={bursts} />}
      <ReplyExtras message={message} name={name} note={note} edit={edit} />
      {sheet.sheet}
    </article>
  )
}

function ReplyTools({ message, position, onPage, actions, onSheet }: Pick<ReplyProps, 'message' | 'position' | 'onPage'> & { actions: Action[]; onSheet: () => void }) {
  return (
    <span className="reply-tools">
      <Stamp value={shownAt(message)} />
      {position && (
        <span className="pager" role="group" aria-label="Reply versions">
          <PageButton label="Previous version" step={-1} disabled={position[0] === 0} onPage={onPage}><ChevronLeft aria-hidden="true" /></PageButton>
          <span>{position[0] + 1} of {position[1]}{message.active ? ', current' : ''}</span>
          <PageButton label="Next version" step={1} disabled={position[0] === position[1] - 1} onPage={onPage}><ChevronRight aria-hidden="true" /></PageButton>
        </span>
      )}
      <MessageActions message={message} actions={actions} onSheet={onSheet} />
    </span>
  )
}

const MOMENT = 'Keep as a shared moment'
const REMOVE_SCENE = 'Remove what happened'

/** A finished reply can be reworded, remembered (what they said about themselves, companion/self_facts.py) or kept
 * as a shared moment. One the user stopped, or the model cut short, can be finished by hand with Edit; one that
 * failed can still be a branch point. */
function replyActions(message: Message, streaming: boolean, { onRemember, onEdit, onBranch, onMoment }: Record<'onRemember' | 'onEdit' | 'onBranch' | 'onMoment', Act>): Action[] {
  if (message.redacted || streaming || message.status === 'withheld') return []
  const branch: Action = ['Branch from here', <GitBranch key="icon" aria-hidden="true" />, onBranch]
  const edit: Action = ['Edit', <Pencil key="icon" aria-hidden="true" />, onEdit]
  if (message.status === 'complete') return [['Remember this', <BookmarkPlus key="icon" aria-hidden="true" />, onRemember], edit, [MOMENT, <HeartHandshake key="icon" aria-hidden="true" />, onMoment], branch]
  return unfinished(message) ? [edit, branch] : [branch]
}

/** A picture the reply sent can be made again or taken out of the chat (the same buttons show on it with a mouse). */
function photoActions(edit: PhotoEdit): [Action[], Action[]] {
  return [
    edit.canReroll ? [['New picture', <RefreshCw key="icon" aria-hidden="true" />, edit.reroll]] : [],
    edit.canRemove ? [['Remove picture', <Trash2 key="icon" aria-hidden="true" />, edit.remove, 'danger']] : [],
  ]
}

/** "Pin their voice" after Remember this on a finished reply: pins it for their voice in every reply
 * (companion/memory/voice.py), or unpins it. */
function withVoice(actions: Action[], message: Message, voice: ContextType<typeof VoiceActions>): Action[] {
  if (!voice || message.status !== 'complete' || message.redacted || !actions.length) return actions
  const action: Action = pinnedIn(voice.pins, message)
    ? ['Unpin their voice', <PinOff key="icon" aria-hidden="true" />, voice.toggle]
    : ['Pin their voice', <Pin key="icon" aria-hidden="true" />, voice.toggle]
  return [actions[0], action, ...actions.slice(1)]
}

/** "Remove what happened" on the reply that answered it, for a moment that was wrong for the scene: after the reply's own
 * actions, as taking something away is. */
function sceneActions(message: Message, streaming: boolean, scene?: () => void): Action[] {
  if (!scene || streaming || message.redacted || message.status === 'withheld') return []
  return [[REMOVE_SCENE, <Trash2 key="icon" aria-hidden="true" />, scene, 'danger']]
}

/** What follows a reply once it shows: the picture it sent and a note on how it ended. The note is the app speaking,
 * not the companion, so it sits in its own box (styles.css .system-note). */
function ReplyExtras({ message, name, note, edit }: { message: Message; name: string; note: string | null; edit: PhotoEdit }) {
  return (
    <>
      {message.photo && <ChatPhoto message={message} name={name} edit={edit} />}
      {note && <SystemNote failed={message.status === 'failed'}>{note}</SystemNote>}
    </>
  )
}

function SystemNote({ failed, children }: { failed: boolean; children: string }) {
  const Icon = failed ? AlertCircle : Info
  return <p className={failed ? 'system-note system-note-error' : 'system-note'} role="note"><Icon aria-hidden="true" /><span>{children}</span></p>
}

/** Before any text arrives, a quiet placeholder; the line above the message box says what is happening. */
function ReplyBody({ text, streaming, bursts }: { text: string; streaming: boolean; bursts: boolean }) {
  return (
    <div className={bursts ? 'prose bursts' : 'prose'}>
      {text ? <Paragraphs text={text} bursts={bursts} /> : streaming ? <p className="typing subtle" aria-hidden="true">…</p> : null}
    </div>
  )
}

/** True until the reply's time comes; re-renders once at that moment. A failed reply is never held. */
function useHeld(message: Message | undefined): boolean {
  const [now, setNow] = useState(() => appNow())
  const held = !!message && waitsUntilLater(message, now)
  const until = message?.held_until
  useEffect(() => {
    if (!held || !until) return undefined
    const timer = window.setTimeout(() => setNow(appNow()), Math.min(realDelay(Date.parse(until) - now) + 500, 2 ** 31 - 1))
    return () => window.clearTimeout(timer)
  }, [held, until, now])
  return held
}

/** Shown by the Community style; the other styles hide it. Decorative, since the article is already named. */
function Avatar({ name, companion = false }: { name: string; companion?: boolean }) {
  const portrait = usePortrait()
  if (companion && portrait) return <img className="avatar" src={portrait} alt="" aria-hidden="true" />
  return <span className="avatar" aria-hidden="true">{name.slice(0, 1).toUpperCase()}</span>
}

/** Marked unavailable rather than disabled at either end, so paging to the first or last version keeps keyboard focus on it. */
export function PageButton({ label, step, disabled, onPage, children }: { label: string; step: number; disabled: boolean; onPage: (step: number) => void; children: ReactNode }) {
  return <button type="button" className="icon-button" aria-label={label} aria-disabled={disabled} onClick={() => !disabled && onPage(step)}>{children}</button>
}

function classes(base: string, flags: Record<string, boolean>) {
  return [base, ...Object.keys(flags).filter((flag) => flags[flag])].join(' ')
}
