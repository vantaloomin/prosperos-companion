import { appNow } from '../../appTime.ts'
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown } from 'lucide-react'
import { api, ApiError } from '../../api'
import type { Companion, DeclineResult, History, Message, RememberResult, SearchResult, SendResult, StoryVisit } from '../../types'
import { HISTORY_KEY, MEMORIES_KEY, type View } from '../../companion'
import { Loading, Notice } from '../../components/Feedback'
import { ErrorNotice } from '../../components/ErrorNotice'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { useReturnFocus } from '../../components/returnFocus'
import { REMEMBER_KEY, rememberedText } from '../memories/memoryGroups'
import { keptSaying } from '../character/selfFactText'
import { Composer } from './Composer'
import { ConversationHeader } from './ConversationHeader'
import { ConversationSearch } from './ConversationSearch'
import { GettingStarted } from './GettingStarted'
import { releaseHeld, waitsUntilLater } from './held'
import { ActivityLine } from './ActivityLine'
import type { Phase } from './activity'
import { TurnView } from './TurnView'
import { EditDialog, ReplyEditDialog, TimelinePanel } from './Timelines'
import { useCurrentTimeline } from './useTimelines'
import { applyChosen, applyFinished, endsOlderHistory, followUpAfter, groupTurns, liveFor, mergeMessages, replyAnnouncement, streamingIds, turnKey, latestUser, lastUserMessage, newestScene, answerShown, answersBeingWritten, type RemovedScene } from './turns'
import { useReplyStream } from './useReplyStream'
import { loadBack } from './search'
import { useDraft } from './useDraft'
import { useOoc } from './useOoc'
import { latest, useScrollAway } from './useScrollAway'
import { useChatStyle } from './useChatStyle'
import { playCue } from './imSounds'
import { NovelStage } from './NovelStage'
import { latestPhotoId } from './photoState'
import { AwayRecap } from './AwayRecap'
import { WhereStrip } from './WhereStrip'
import { ApartStrip } from './ApartStrip'
import { useWhere } from './useWhere'
import { useChatWeather } from './useChatWeather'
import { useWeatherSound } from './useWeatherSound'
import { WeatherBand } from './WeatherBand'
import type { Weather } from './weather'
import { WHERE_KEY, notTexting } from './whereText'
import { TOGETHER_KEY } from '../today/outingText'
import { ChatSidebar } from '../chats/ChatSidebar'
import { openNewGroup } from '../chats/newGroupStore'
import { newInList, readThrough } from '../chats/chatText'
import { useChats, useMarkRead } from '../chats/useChats'
import { takeArrival, takeNote } from '../worlds/arrival'
import { StartedNote } from '../character/StartedNote'
import { pinnedIn, useSetVoicePin, useVoicePins, VoiceActions } from './voicePins'
import { useChatLook } from './useTheirLook'
import { notesBefore, notesAfter } from './lookNotes'
import { visitText } from './storyVisits'
import { useStoryVisits } from './useStoryVisits'
import { openStoryAt } from '../story/storyTarget'
import { THEIR_LOOK_KEY } from './theirLook'
import { AiNoticeLine } from '../../components/Safety'

const PAGE = 100

function arrival() {
  const text = takeArrival()
  return text ? { tone: 'info' as const, text } : null
}
const JUMP_PAGE = 500

/** "Dana changed their colors.": a muted line where the app changed their look, never a message. */
function LookNotes({ notes }: { notes: { text: string; at: string }[] }) {
  return <>{notes.map((note) => <p key={note.at} className="group-note look-note" role="note">{note.text}</p>)}</>
}

/** "Now in Givardon, opened from your main tab.": once, as one of the app's own lines under the chat so far, after
 * the main tab moved this one to another world (src/features/worlds/tabs.ts). */
function MovedNote() {
  const [text] = useState(takeNote)
  return text ? <p className="group-note look-note" role="note">{text}</p> : null
}

/** Time spent together in the Story, at the point in the chat it happened (companion/story_visits.py): the scene is
 * part of the same life, so the chat says it was there. "Read it" opens the Story at that chapter. */
function StoryVisitNotes({ visits, go }: { visits: StoryVisit[]; go: (view: View) => void }) {
  const now = appNow()
  return <>{visits.map((visit) => (
    <p key={visit.id} className="group-note look-note" role="note">{visitText(visit, now)}
      {visit.chapter !== null && <> · <button type="button" className="text-button inline" onClick={() => { openStoryAt(visit.chapter ?? 1); go('story') }}>Read it</button></>}
    </p>))}</>
}

function ReplyFollower({ id, onText, onPhase, onDone, onLost }: { id: string; onText: (id: string, text: string) => void; onPhase: (id: string, phase: Phase) => void; onDone: (reply: Message) => void; onLost: (id: string) => void }) {
  useReplyStream(id, { onText, onPhase, onDone, onLost })
  return null
}

/** A text the chat list has and this chat does not, such as one another device's check brought in (useTexts.ts): the
 * chat reads itself again, once for each such text. */
function useNewInList(companionId: string, messages: Message[], loaded: boolean) {
  const client = useQueryClient()
  const asked = useRef<string | null>(null)
  const at = newInList(useChats().data?.chats ?? [], companionId, messages)
  useEffect(() => {
    if (!loaded || !at || asked.current === at) return
    asked.current = at
    void client.invalidateQueries({ queryKey: HISTORY_KEY })
  }, [loaded, at, client])
}

export function Conversation({ companion, go }: { companion: Companion; go: (view: View) => void }) {
  const client = useQueryClient()
  const history = useQuery({ queryKey: HISTORY_KEY, queryFn: () => api<History>(`/conversation?limit=${PAGE}`) })
  const messages = useMemo(() => history.data?.messages ?? [], [history.data])
  const [live, setLive] = useState<Record<string, string>>({})
  const [phases, setPhases] = useState<Record<string, Phase>>({})
  const [announcement, setAnnouncement] = useState('')
  const [notice, setNotice] = useState<ChatNotice | null>(arrival)
  const [exhausted, setExhausted] = useState(false)
  const [declining, setDeclining] = useState<Message | null>(null)
  const [editing, setEditing] = useState<Message | null>(null)
  const [branching, setBranching] = useState<Message | null>(null)
  const [found, setFound] = useState<{ id: string; at: number } | null>(null)
  const draft = useDraft()
  // In person or on the phone, texting habits like bursts stop (companion/life/together.py, calls.py).
  const together = notTexting(useWhere().data)
  const ooc = useOoc()
  const transcript = useRef<HTMLDivElement>(null)
  const pinned = useRef(true)
  const name = companion.version.name
  const chat = useChatStyle()
  const sounds = useRef(chat.sounds)
  useEffect(() => { sounds.current = chat.sounds })

  const timeline = useCurrentTimeline(draft, () => setNotice(null))
  useMarkRead(companion.active_timeline_id, readThrough(messages, appNow()))
  useNewInList(companion.id, messages, history.isSuccess)
  const update = useCallback((change: (messages: Message[]) => Message[]) => {
    client.setQueryData<History>(HISTORY_KEY, (current) => current && { ...current, messages: change(current.messages) })
  }, [client])

  const onText = useCallback((id: string, text: string) => setLive((current) => ({ ...current, [id]: text })), [])
  const onPhase = useCallback((id: string, phase: Phase) => setPhases((current) => ({ ...current, [id]: phase })), [])
  const onDone = useCallback((reply: Message) => {
    if (reply.superseded_at) {
      // The user wrote again before it showed; the reply to their new message takes its place.
      update((current) => current.filter((message) => message.id !== reply.id))
      setLive((current) => { const next = { ...current }; delete next[reply.id]; return next })
      return
    }
    setPhases((current) => { const next = { ...current }; delete next[reply.id]; return next })
    // A reply that shows at once shows the ones held before it; a held one stays quiet until its time.
    // One that failed shows now, so an error is never hidden behind the companion being busy.
    const held = waitsUntilLater(reply, appNow())
    update((current) => applyFinished(held ? current : releaseHeld(current, reply.seq, reply.created_at), reply))
    setLive((current) => { const next = { ...current }; delete next[reply.id]; return next })
    if (held) return
    void client.invalidateQueries({ queryKey: WHERE_KEY })
    void client.invalidateQueries({ queryKey: TOGETHER_KEY })  // Today's Out together card follows the scene too (companion/life/scene_now.py).
    void client.invalidateQueries({ queryKey: THEIR_LOOK_KEY })  // A reply can move their mood, and so their shade.
    setAnnouncement(replyAnnouncement(name, reply))
    if (sounds.current && reply.status === 'complete') playCue('message')
  }, [update, name, client])
  const onLost = useCallback(() => { void client.invalidateQueries({ queryKey: HISTORY_KEY }) }, [client])

  // Keep the newest text in view only while the reader is already at the bottom; never pull them away from history.
  useEffect(() => {
    const element = transcript.current
    if (element && pinned.current) element.scrollTop = latest(element)
  }, [messages, live])
  // Bring a search result into view once its page is rendered, and move focus to it for keyboard and screen reader users.
  useEffect(() => {
    const element = found ? document.getElementById(`message-${found.id}`) : null
    if (!element) return
    element.scrollIntoView({ block: 'center' })
    element.focus({ preventScroll: true })
  }, [found])
  const scroll = useScrollAway(transcript, pinned)

  const accept = (result: SendResult) => {
    const dropped = new Set(result.dropped ?? [])
    update((current) => mergeMessages(current.filter((message) => !dropped.has(message.id)), [result.message, result.reply, result.follow_up]))
    if (result.connection === 'not_configured') setNotice({ tone: 'info', text: `Your message is saved. Connect a model in Settings so ${name} can reply.`, settings: true })
    else setNotice(null)
    setFound(null)
    pinned.current = true
  }
  const fail = (error: unknown) => setNotice({ tone: 'error', text: error instanceof Error ? error.message : 'That did not work. Please try again.', settings: error instanceof ApiError && error.code === 'not_configured' })

  const send = async () => {
    const { clientId, pictures = [] } = draft.value
    const text = ooc.route(draft.value.text)
    if (!text.trim() && !pictures.length) { draft.clear(); return }
    draft.setSending(true)
    try {
      accept(await api<SendResult>('/conversation/messages?wait=false', { text, client_id: clientId, picture_ids: pictures.map((picture) => picture.id), companion_id: companion.id }))
      draft.clear()
      // A visit asked for, or a goodbye, is settled as the message is sent (companion/life/together.py).
      void client.invalidateQueries({ queryKey: WHERE_KEY })
      void client.invalidateQueries({ queryKey: TOGETHER_KEY })
    } catch (error) { fail(error) } finally { draft.setSending(false) }
  }
  const retry = async (userId: string, profileId?: string) => {
    // The retry button leaves while the new reply is written; the message box is where Escape stops it.
    document.getElementById('composer-text')?.focus()
    const only = profileId ? `&profile_id=${encodeURIComponent(profileId)}` : ''
    try { accept(await api<SendResult>(`/conversation/messages/${userId}/alternatives?wait=false${only}`, {})); return true } catch (error) { fail(error); return false }
  }
  const choose = async (version: Message) => {
    update((current) => applyChosen(current, version))
    try { await api(`/conversation/replies/${version.id}/choose`, {}) } catch (error) { fail(error); void client.invalidateQueries({ queryKey: HISTORY_KEY }) }
  }
  const stop = async (replyId: string) => {
    try { await api(`/conversation/replies/${replyId}/stop`, {}) } catch (error) { fail(error) }
  }
  const remember = async (message: Message) => {
    try {
      const result = await api<RememberResult>(`/conversation/messages/${message.id}/remember`, {})
      if (result.self_facts?.length) {
        setNotice({ tone: 'info', text: keptSaying(name, result.self_facts) })
        void client.invalidateQueries({ queryKey: ['self-facts'] })
        return
      }
      if (result.memories.length) {
        setNotice({ tone: 'info', text: rememberedText(name, result.memories) })
        void client.invalidateQueries({ queryKey: MEMORIES_KEY })
        return
      }
    } catch (error) { fail(error); return }
    // Nothing recognisable: open the form with the message so the user writes it the way it should be kept.
    try { sessionStorage.setItem(REMEMBER_KEY, JSON.stringify({ messageId: message.id, text: message.text })) } catch { /* The form opens empty. */ }
    go('memories')
  }
  // A shared moment is written in the user's own words, so the form opens on that kind with the message in it.
  const moment = (message: Message) => {
    const request = { messageId: message.id, text: message.text, layer: 'shared_experience', from: message.role === 'companion' ? name : undefined }
    try { sessionStorage.setItem(REMEMBER_KEY, JSON.stringify(request)) } catch { /* The form opens empty. */ }
    go('memories')
  }
  // A moment that was wrong for the scene (companion/life/out_moments.py): out of the chat and out of what they are
  // told. On the newest message they answer again without it; an older reply stays as it was said. Undo puts the
  // line back, and the answer that was showing with it.
  const sceneOf = (messageId: string, moment?: Message['moment']) => {
    update((current) => current.map((item) => item.id === messageId ? { ...item, moment } : item))
    void client.invalidateQueries({ queryKey: TOGETHER_KEY })
  }
  const removeScene = async (message: Message) => {
    const moment = message.moment
    if (!moment) return
    try {
      await api(`/life/moments/${moment.id}/remove`, {})
      sceneOf(message.id)
      const newest = message.id === lastUserMessage(messages)
      const undo: RemovedScene = { messageId: message.id, moment, answer: newest ? answerShown(messages, message.id) : undefined }
      // Asked first: a reply on its way clears the notice, and this one has to stay for its Undo.
      if (newest && !await retry(message.id)) return
      setNotice({ tone: 'info', text: newest ? `Removed. ${name} answers again without it.` : 'Removed.', undo })
    } catch (error) { fail(error) }
  }
  const restoreScene = async ({ messageId, moment, answer }: RemovedScene) => {
    setNotice(null)
    try {
      await api(`/life/moments/${moment.id}/restore`, {})
      sceneOf(messageId, moment)
      await Promise.all(answersBeingWritten(messages, messageId).map(stop))
      if (answer) await choose(answer)
    } catch (error) { fail(error) }
  }
  const voicePins = useVoicePins()
  const setVoicePin = useSetVoicePin()
  const toggleVoice = async (message: Message) => {
    const pinned = !pinnedIn(voicePins.data?.pins, message)
    try {
      await setVoicePin(message, pinned)
      setNotice({ tone: 'info', text: pinned ? `Pinned. ${name}'s replies will keep sounding like this one.` : 'Unpinned. The app picks from replies you kept instead.' })
    } catch (error) { fail(error) }
  }
  const decline = async (message: Message) => {
    setDeclining(null)
    try {
      const result = await api<DeclineResult>(`/conversation/messages/${message.id}/decline-memory`, {})
      const removed = result.removed_memory_ids.length
      setNotice({ tone: 'info', text: `${name} won't form memories from that message. It stays in your conversation.${removed ? ` ${removed} memor${removed === 1 ? 'y' : 'ies'} saved automatically from it ${removed === 1 ? 'was' : 'were'} removed.` : ''}` })
      if (removed) void client.invalidateQueries({ queryKey: MEMORIES_KEY })
    } catch (error) { fail(error) }
  }
  const loadEarlier = async () => {
    const before = messages[0]?.seq
    try {
      const page = await api<History>(`/conversation?limit=${PAGE}${before ? `&before_seq=${before}` : ''}`)
      update((current) => mergeMessages(current, page.messages))
      setExhausted(page.messages.length < PAGE)
    } catch (error) { fail(error) }
  }

  const jumpTo = async (result: SearchResult) => {
    try {
      const back = await loadBack(messages[0]?.seq, result.seq, JUMP_PAGE,
        async (before) => (await api<History>(`/conversation?limit=${JUMP_PAGE}&before_seq=${before}`)).messages)
      if (back.messages.length) update((current) => mergeMessages(current, back.messages))
      if (back.exhausted) setExhausted(true)
    } catch (error) { fail(error); return false }
    pinned.current = false
    setFound({ id: result.id, at: Date.now() })
    return true
  }

  // Stable handlers and turns, so a streaming reply re-renders its own turn rather than the whole transcript.
  const handlers = useRef({ retry, choose, remember, moment, toggleVoice, removeScene })
  useEffect(() => { handlers.current = { retry, choose, remember, moment, toggleVoice, removeScene } })
  const turnActions = useMemo(() => ({
    retry: (id: string, profileId?: string) => void handlers.current.retry(id, profileId),
    choose: (version: Message) => void handlers.current.choose(version),
    remember: (message: Message) => void handlers.current.remember(message),
    moment: (message: Message) => handlers.current.moment(message),
    removeScene: (message: Message) => void handlers.current.removeScene(message),
    decline: setDeclining,
    edit: setEditing,
    branch: setBranching,
  }), [])
  const voice = useMemo(() => ({ pins: voicePins.data?.pins, toggle: (message: Message) => void handlers.current.toggleVoice(message) }), [voicePins.data])
  const turns = useMemo(() => groupTurns(messages), [messages])
  const starting = noTurnsYet(history.isSuccess, turns.length)
  const following = streamingIds(messages)
  const latestUserId = latestUser(turns)
  const followUp = followUpAfter(turns)
  // A held reply written in the background stays out of sight: no Stop, and the user can keep writing (pacing.take_over).
  const writing = messages.filter((message) => following.includes(message.id) && !waitsUntilLater(message, appNow())).map((message) => message.id)
  const streaming = writing.length > 0
  const hasEarlier = !exhausted && messages.length >= PAGE
  // Their own colour and name font (companion/their_look.py), and the lines where the app changed them.
  const section = useRef<HTMLElement>(null)
  const look = useChatLook(section)
  // Finished visits in the Story, each a line where it happened (companion/story_visits.py).
  const visits = useStoryVisits()
  // The weather the two of them are in, at the edges while together in person (companion/life/sky.py).
  const weather = useChatWeather()
  useWeatherSound(weather)

  return (
    <div className={`chat-shell shell-${chat.style}`}>
      <ChatSidebar style={chat.style} retroDark={chat.retroDark} go={go} />
      <section ref={section} className={`conversation chat-${chat.style}${chat.retroDark ? ' retro-dark' : ''}${look.className}`} style={look.style}
        data-their-font={look.font} aria-label={`Conversation with ${name}`}>
        <ConversationTop companion={companion} go={go} onJump={jumpTo} timeline={timeline} stage={chat.style === 'novel'} photoId={latestPhotoId(messages)} scene={newestScene(turns)} weather={weather} />
        <WeatherBand weather={weather} />
        {following.map((id) => <ReplyFollower key={id} id={id} onText={onText} onPhase={onPhase} onDone={onDone} onLost={onLost} />)}
        <div className="transcript" ref={transcript} onScroll={scroll.onScroll} data-start={starting ? '' : undefined} role="log" aria-label="Messages" aria-live="off" tabIndex={0}>
          <div className="reading-column">
            <AiNoticeLine />
            {history.isPending && <Loading label="Loading the conversation" />}
            {history.isError && <ErrorNotice error={history.error} />}
            {hasEarlier && <button type="button" className="text-button load-earlier" onClick={loadEarlier}>Show earlier messages</button>}
            {starting && <GettingStarted companion={companion} go={go} />}
            <VoiceActions.Provider value={voice}>
            {turns.map((turn, index) => (
              <Fragment key={turnKey(turn)}>
                <LookNotes notes={notesBefore(look.changes, turns, index)} />
                <StoryVisitNotes visits={notesBefore(visits, turns, index)} go={go} />
                <TurnView turn={turn} name={name} live={liveFor(turn, live)} isLatest={turnKey(turn) === latestUserId} busy={turnKey(turn) === latestUserId && streaming} onRetry={turnActions.retry} onChoose={turnActions.choose} onRemember={turnActions.remember} onDecline={turnActions.decline} onEdit={turnActions.edit} onBranch={turnActions.branch} onMoment={turnActions.moment} onRemoveScene={turnActions.removeScene} bursts={!!companion.version.definition.texting?.bursts && !together} highlight={found?.id} newest={turn === turns.at(-1)} followUp={turnKey(turn) === latestUserId ? followUp : undefined} />
                {endsOlderHistory(turns, index) && <p className="history-end subtle">Older history from an old chat ends here</p>}
              </Fragment>
            ))}
            <LookNotes notes={notesAfter(look.changes, turns)} />
            <StoryVisitNotes visits={notesAfter(visits, turns)} go={go} />
            <MovedNote />
            <StartedNote key={companion.id} companionId={companion.id} messages={messages} />
            </VoiceActions.Provider>
          </div>
          {scroll.away && <div className="jump-latest"><button type="button" className="icon-button" aria-label="Jump to the newest messages" onClick={scroll.toLatest}><ArrowDown aria-hidden="true" /></button></div>}
        </div>
        <div className="visually-hidden" role="status" aria-live="polite">{announcement}</div>
        <ActivityLine messages={messages} phases={phases} sending={draft.sending} aside={ooc.note} />
        <AwayRecap name={name} />
        <WhereStrip name={name} />
        <ApartStrip name={name} />
        <ConversationNotice notice={notice} go={go} onUndo={(removed) => void restoreScene(removed)} />
        <MessageDialogs name={name} editing={editing} branching={branching} onClose={() => { setEditing(null); setBranching(null) }} onNotice={(text) => setNotice({ tone: 'info', text })}
          onReworded={(id, text) => {
            // A stopped reply that was edited became the finished one, so the turn reloads to show it as kept.
            const was = messages.find((message) => message.id === id)
            update((current) => current.map((message) => message.id === id ? { ...message, text } : message))
            if (was && was.status !== 'complete') void client.invalidateQueries({ queryKey: HISTORY_KEY })
          }} />
        {declining && <DeclineDialog name={name} onCancel={() => setDeclining(null)} onConfirm={() => void decline(declining)} />}
        <Composer name={name} chat={`companion:${companion.id}`} talking={together} draft={draft} streaming={streaming} compact={scroll.away} onSend={send} onStop={() => writing.forEach((id) => void stop(id))} />
      </section>
    </div>
  )
}

function ConversationTop({ companion, go, onJump, timeline, stage, photoId, scene, weather }: { companion: Companion; go: (view: View) => void; onJump: (result: SearchResult) => Promise<boolean>; timeline: string | null; stage: boolean; photoId: string | null; scene?: string; weather: Weather | null }) {
  const [open, setOpen] = useState<'search' | 'timelines' | null>(null)
  const searchButton = useReturnFocus<HTMLButtonElement>(open === 'search')
  const pick = async (result: SearchResult) => { if (await onJump(result)) setOpen(null) }
  const toggle = (panel: 'search' | 'timelines') => setOpen((current) => current === panel ? null : panel)
  return <>
    <ConversationHeader companion={companion} searching={open === 'search'} searchButton={searchButton} onSearch={() => toggle('search')}
      timeline={timeline} onTimelines={() => toggle('timelines')} onGroups={() => openNewGroup([companion.id])} onBack={() => go('chats')} go={go} onProfile={() => go('feed')} />
    {open === 'search' && <ConversationSearch name={companion.version.name} onPick={(result) => void pick(result)} onClose={() => setOpen(null)} />}
    {open === 'timelines' && <TimelinePanel name={companion.version.name} onClose={() => setOpen(null)} />}
    {stage && <NovelStage name={companion.version.name} photoId={photoId} scene={scene} weather={weather} />}
  </>
}

/** Edit (your message: a new timeline; theirs: in place) and Branch from here. */
function MessageDialogs({ name, editing, branching, onClose, onNotice, onReworded }: { name: string; editing: Message | null; branching: Message | null; onClose: () => void; onNotice: (text: string) => void; onReworded: (id: string, text: string) => void }) {
  if (branching) return <EditDialog branch message={branching} name={name} onClose={onClose} onDone={() => { onClose(); onNotice(`You're on the new timeline. It goes on from that message.`) }} />
  if (editing?.role === 'companion') return <ReplyEditDialog message={editing} name={name} onClose={onClose} onDone={(text) => { onReworded(editing.id, text); onClose() }} />
  if (editing) return <EditDialog message={editing} name={name} onClose={onClose} onDone={() => { onClose(); onNotice(`You're on the new timeline. Your edited message is in the box below; send it when you're ready.`) }} />
  return null
}

type ChatNotice = { tone: 'info' | 'error'; text: string; settings?: boolean; undo?: RemovedScene }

function ConversationNotice({ notice, go, onUndo }: { notice: ChatNotice | null; go: (view: View) => void; onUndo: (removed: RemovedScene) => void }) {
  if (!notice) return null
  const undo = notice.undo
  const action = notice.settings ? <button type="button" className="text-button" onClick={() => go('settings/models')}>Open Settings</button>
    : undo ? <button type="button" className="text-button" onClick={() => onUndo(undo)}>Undo</button> : undefined
  return (
    <div className="conversation-notice">
      <Notice tone={notice.tone} action={action}>{notice.text}</Notice>
    </div>
  )
}

function DeclineDialog({ name, onCancel, onConfirm }: { name: string; onCancel: () => void; onConfirm: () => void }) {
  return (
    <ConfirmDialog title="Don't remember this message?" onClose={onCancel} actions={<>
      <button type="button" className="button" onClick={onCancel}>Cancel</button>
      <button type="button" className="button primary" onClick={onConfirm}>Don't remember it</button>
    </>}>
      <p>{name} won't turn this message into a memory, now or later. The message itself stays in your conversation.</p>
    </ConfirmDialog>
  )
}

/** Loaded and nothing said yet: Getting started shows, and the transcript reads it from the top (useScrollAway.ts). */
function noTurnsYet(loaded: boolean, turns: number): boolean {
  return loaded && turns === 0
}
