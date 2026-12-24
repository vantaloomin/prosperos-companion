import { useEffect, useRef, useState, type FormEvent, type ReactNode, type RefObject } from 'react'
import { EyeOff, Eye, Info, MessageCircle, MoreHorizontal, Send, SmilePlus, Trash2, UserRound } from 'lucide-react'
import type { FeedPost, Reaction } from '../../types'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Menu, type MenuEntry } from '../../components/Menu'
import { REACTIONS, SEEN_STEPS, seenEnough, whatHappened } from './feedState'
import { PostImage } from './PostImage'
import { Audience, PostPlace, SocialBody } from './SocialPost'
import { usePortrait } from '../conversation/portrait'
import { Stamp } from '../../components/Stamp'
import { useEraWords } from '../world/useEraWords'
import { say } from '../world/eraWords'

export interface PostActions {
  react: (post: FeedPost, reaction: Reaction) => void
  hide: (post: FeedPost, hidden: boolean) => void
  remove: (post: FeedPost) => void
  discuss: (post: FeedPost, text: string) => Promise<boolean>
  comment: (post: FeedPost, text: string) => Promise<boolean>
  openChat: () => void
  answer: (post: FeedPost, option: string) => Promise<boolean>
  saw: (post: FeedPost) => void
  refresh: () => void
}

export function PostCard({ post, name, actions }: { post: FeedPost; name: string; actions: PostActions }) {
  const card = useRef<HTMLElement>(null)
  const [commenting, setCommenting] = useState(false)
  // The draft outlives closing the box, so closing it by mistake loses nothing.
  const [draft, setDraft] = useState('')
  const [removing, setRemoving] = useState(false)
  const [told, setTold] = useState(false)
  useSeen(card, post, actions)
  const hidden = post.status === 'hidden'
  // The user's own post: nothing to react to or talk over, only to take down.
  const own = post.source === 'user'
  const more = moreItems({ post, told, onTold: () => setTold(!told), onHide: () => actions.hide(post, !hidden), onRemove: () => setRemoving(true) })
  return (
    <article ref={card} tabIndex={-1} className={`post${hidden ? ' hidden-post' : ''}`} aria-labelledby={`post-${post.id}`}>
      <PostHeader post={post} name={name} more={<Menu label="Post actions" icon={MoreHorizontal} items={more} />} />
      {post.intro && <p className="post-intro">{post.intro}</p>}
      <PostBody post={post} actions={actions} told={told} />
      <Audience audience={post.audience} thread={post.thread} poster={post.author.name} />
      {!own && <div className="post-actions">
        <ReactButton post={post} onPick={(reaction) => actions.react(post, reaction)} />
        <button type="button" className="text-button" aria-expanded={commenting} onClick={() => setCommenting(!commenting)}><MessageCircle aria-hidden="true" />Comment</button>
      </div>}
      {commenting && <CommentForm post={post} name={name} actions={actions} text={draft} setText={setDraft} onDone={() => setCommenting(false)} />}
      {removing && (
        <ConfirmDialog title="Remove this post?" onClose={() => setRemoving(false)} actions={<>
          <button type="button" className="button" onClick={() => setRemoving(false)}>Cancel</button>
          <button type="button" className="button danger" onClick={() => { setRemoving(false); actions.remove(post) }}>Remove</button>
        </>}>
          <p>{removeText(post, name)}</p>
        </ConfirmDialog>
      )}
    </article>
  )
}

/** A post is read once the reader has had it on screen. */
function useSeen(card: RefObject<HTMLElement | null>, post: FeedPost, actions: PostActions) {
  // Counted as read once half of the post has been on screen, or a post taller than that has filled half the screen.
  const saw = useRef(() => actions.saw(post))
  useEffect(() => { saw.current = () => actions.saw(post) })
  useEffect(() => {
    const element = card.current
    if (post.read || !element || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(([entry]) => {
      const screen = entry.rootBounds?.height ?? window.innerHeight
      if (entry.isIntersecting && seenEnough(entry.intersectionRatio, entry.intersectionRect.height, screen)) { saw.current(); observer.disconnect() }
    }, { threshold: SEEN_STEPS })
    observer.observe(element)
    return () => observer.disconnect()
  }, [card, post.read])
}

interface MoreArgs { post: FeedPost; told: boolean; onTold: () => void; onHide: () => void; onRemove: () => void }

/** The post's ⋯: what happened in plain words, Hide and Remove. The user's own post can only be taken down. */
function moreItems({ post, told, onTold, onHide, onRemove }: MoreArgs): MenuEntry[] {
  const hidden = post.status === 'hidden'
  const items: MenuEntry[] = []
  if (whatHappened(post).length) items.push({ label: told ? 'Hide what happened' : 'What happened', icon: Info, onSelect: onTold })
  if (post.source !== 'user') items.push({ label: hidden ? 'Show' : 'Hide', icon: hidden ? Eye : EyeOff, onSelect: onHide })
  return [...items, { label: 'Remove', icon: Trash2, onSelect: onRemove }]
}

/** One button for the five reactions: it shows the one picked, and picking that one again takes it off. */
function ReactButton({ post, onPick }: { post: FeedPost; onPick: (reaction: Reaction) => void }) {
  const picked = REACTIONS.find((reaction) => reaction.id === post.reaction)
  return (
    <Menu className="react-menu" label={picked ? `React (${picked.label})` : 'React'} icon={SmilePlus} align="start" items={[]}
      trigger={picked ? <><span aria-hidden="true">{picked.emoji}</span>{picked.label}</> : <><SmilePlus aria-hidden="true" />React</>}
      footer={REACTIONS.map((reaction) => (
        <button key={reaction.id} type="button" role="menuitemradio" className="reaction" aria-checked={reaction === picked} aria-label={reaction.label} title={reaction.label} onClick={() => onPick(reaction.id)}>
          <span aria-hidden="true">{reaction.emoji}</span>
        </button>
      ))} />
  )
}

function removeText(post: FeedPost, name: string) {
  if (post.source === 'user') return 'The post is removed for good, for everyone, with its likes and comments.'
  const life = post.source === 'life' ? ` What happened stays part of ${name}'s life and can still come up in conversation.` : ''
  return `The post is removed for good.${life} To keep it but out of sight, choose Hide instead.`
}

function PostBody({ post, actions, told }: { post: FeedPost; actions: PostActions; told: boolean }) {
  const imageFirst = post.events.length > 1
  return <>
    <PostEvents post={post} told={told} imageFirst={imageFirst} refresh={actions.refresh} />
    {post.source !== 'life' && <SocialBody post={post} told={told} answer={actions.answer} />}
    {post.image && !imageFirst && <PostImage post={post} image={post.image} onChange={actions.refresh} />}
  </>
}

/** Their words about each moment; what happened in plain words is under ⋯. A post of several moments is illustrated by its first, so the picture sits under that one. */
function PostEvents({ post, told, imageFirst, refresh }: { post: FeedPost; told: boolean; imageFirst: boolean; refresh: () => void }) {
  return post.events.map((event, index) => {
    // The post is the companion's own, so its lines say "I".
    const { caption, summary } = event.mine ?? event
    return <div key={event.id} className="post-event">
      <p className="post-caption">{caption}</p>
      {told && caption !== summary && <p className="subtle">{summary}</p>}
      {caption !== summary && <PostPlace place={event.place} />}
      {index === 0 && imageFirst && post.image && <PostImage post={post} image={post.image} onChange={refresh} />}
    </div>
  })
}

/** A friend's post says who they are to the companion ("Kimberly's mom"), never to the user. */
function PostHeader({ post, name, more }: { post: FeedPost; name: string; more: ReactNode }) {
  const role = post.author.role && `${name.trim().split(/\s+/)[0]}'s ${post.author.role}`
  return (
    <header className="post-header">
      <PostAvatar post={post} />
      <span id={`post-${post.id}`} className="speaker">{post.author.name}{role && <span className="post-role"> · {role}</span>}{!post.read && <span className="unread-dot" role="img" aria-label="unread" />}</span>
      <Stamp value={post.occurs_at} />
      {more}
    </header>
  )
}

/** The poster's picture: the companion's profile picture on their own posts, a person on the user's, everyone else's initial. */
function PostAvatar({ post }: { post: FeedPost }) {
  const portrait = usePortrait()
  if (post.author.kind === 'companion' && portrait) return <img className="post-avatar" src={portrait} alt="" aria-hidden="true" />
  if (post.author.kind === 'user') return <span className="post-avatar" aria-hidden="true"><UserRound /></span>
  return <span className="post-avatar" aria-hidden="true">{post.author.name.slice(0, 1).toUpperCase()}</span>
}

/** A comment under the post, which whoever posted answers in the thread; or the same words sent to the companion in
 * chat, as a reply to the post. Commenting comes first: it is what the box looks like it does. */
function CommentForm({ post, name, actions, text, setText, onDone }: { post: FeedPost; name: string; actions: PostActions; text: string; setText: (text: string) => void; onDone: () => void }) {
  const [busy, setBusy] = useState(false)
  const words = useEraWords()
  const first = name.trim().split(/\s+/)[0] || name
  const send = async (how: 'comment' | 'discuss') => {
    if (busy) return
    if (!text.trim()) {
      // Nothing typed: "Message … instead" just opens the chat.
      if (how === 'discuss') actions.openChat()
      return
    }
    setBusy(true)
    if (await actions[how](post, text.trim())) {
      setText('')
      onDone()
    }
    setBusy(false)
  }
  const submit = (event: FormEvent) => { event.preventDefault(); void send('comment') }
  return (
    <form className="discuss-form" onSubmit={submit}>
      <label className="visually-hidden" htmlFor={`comment-${post.id}`}>Write a comment</label>
      <textarea id={`comment-${post.id}`} rows={2} value={text} maxLength={1000} autoFocus placeholder="Write a comment"
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); void send('comment') }
          if (event.key === 'Escape') { event.preventDefault(); onDone() }
        }} />
      <div className="form-actions discuss-actions">
        <button type="submit" className="button primary" disabled={busy || !text.trim()}>Comment</button>
        <button type="button" className="text-button" disabled={busy} onClick={() => void send('discuss')}><Send aria-hidden="true" />{say(words, 'message_to', first)} instead</button>
      </div>
    </form>
  )
}
