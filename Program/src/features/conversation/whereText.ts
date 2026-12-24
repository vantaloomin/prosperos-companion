/** Together or apart (companion/life/together.py): the "where you are" strip's state and wording, kept apart from the component for tests. */
import { dayText, timeText, type Outing } from '../today/outingText.ts'
import { MODERN_WORDS, say, type EraWords } from '../world/eraWords.ts'
import { firstName } from '../watch/watchText.ts'
import type { Weather } from './weather.ts'

export const WHERE_KEY = ['where']

/** Out somewhere, at their place, at yours, or a knock at your door; apart in the same city, or long distance; on a call, or ringing you; a weekend visit across the distance, them staying with you or you with them. */
export type WhereKind = 'apart' | 'heading-home' | 'long-distance' | 'out' | 'theirs' | 'yours' | 'knock' | 'call' | 'ringing' | 'staying' | 'hosting' | 'away' | 'home'
export interface WhereOuting extends Outing { not_now: boolean }
/** A call (companion/life/calls.py): on, ringing, or one that just ended or went unanswered. `direction` is who called: 'you' or 'them'. */
export interface WhereCall { id: string; direction: 'you' | 'them'; status: 'ringing' | 'on' | 'missed' | 'declined' | 'ended'; started_at: string | null; until_at: string | null; ended_at: string | null }
/** A weekend visit under way (companion/life/long_distance.py): 'to-you' when they came to stay with you, 'host' when you went to stay with them, 'together' away together (companion/life/away_together.py; `prep` "in", "on" or "at" the place). `leave_at` is when the visit ends on its last day. */
export interface WhereVisit { id: string; direction: 'to-you' | 'host' | 'together'; city_name: string; start_date: string; end_date: string; leave_at: string; prep?: string }
/** Living together (companion/life/moving_in.py): both home of an evening, or you out for a while (`until`). */
export interface WhereHome { status: 'home' | 'out'; until?: string; they_home?: boolean }
/** On their way home after a meetup (companion/life/heading_home.py): how ('walk', 'car', 'bus', ...), in words ("driving home"), and when they are back ('18:10'). */
export interface WhereHeading { outing_id: string; place: string; by: string; words: string; back: string }
/** The Story as their chat shows it (companion/story.py for_chat): `with` while time together in the Story is going on, `meet` when their day has them somewhere the Story can go, `plan` the outing under way that the Story can play. */
export interface WhereStory { with: { place: string } | null; meet: { place: string; /** The story is at that place already. */ here?: boolean } | null; plan: string | null }
export interface WhereState { state: 'together' | 'apart' | 'call'; kind: WhereKind; text: string; outing: WhereOuting | null; call?: WhereCall | null; visit?: WhereVisit | null; home?: WhereHome | null; heading?: WhereHeading | null; story?: WhereStory | null; /** While together in person (companion/life/sky.py). */ weather?: Weather | null }
export interface CompanionWhere { state: 'together' | 'apart' | 'call'; kind: WhereKind; text: string }

/** What the strip says: a lead, the place (linked to the map when it is out in town) and how long. */
export interface StripLine { lead: string; place: { id: string; name: string } | null; tail: string; /** A shorter lead for the phone, when there is one. */ short?: string
  /** The place they move on to next (companion/life/onward.py), after ", then ". */ then?: { id: string; name: string } | null
  /** One line, cut with an ellipsis, for places the chat took them (Iris, 2026-11-10). */ clip?: boolean }
/** The strip's one button: Head home (Call it a night at your own wedding), Say goodbye, Not now, or Undo just after
 * one of those. */
export interface StripAction { action: 'home' | 'undo' | 'back'; label: string }
/** A call's buttons: Decline and Answer while it rings, End call while it is on, Call back after one you missed. */
export interface CallAction { action: 'answer' | 'decline' | 'end' | 'call'; label: string }

/** Null while apart: the strip shows only time together, or a call. */
export function stripLine(where: WhereState | undefined, name: string, words: EraWords = MODERN_WORDS): StripLine | null {
  if (!where) return null
  const other = otherLine(where, name, words)
  if (other) return other
  const outing = where.outing
  if (!outing) return null
  // First names on the strip: "Dana is at your place" (Iris, 2026-11-10).
  const first = firstName(name)
  return outing.state === 'done' ? endedLine(where.kind, outing, first) : liveLine(where.kind, outing, first)
}

/** On the bus, on the way somewhere, outside a place: no "until" while they are on the move (Iris, 2026-11-10). */
const ON_THE_MOVE = new Set(['transit', 'way', 'outside'])

/** A call, a weekend visit, or on their way home: anything on the strip but an outing. */
function otherLine(where: WhereState, name: string, words: EraWords): StripLine | null {
  if (where.call) return callLine(where.call, name, words)
  if (where.visit) return visitLine(where.visit, name)
  return where.heading ? headingLine(where.heading, name) : null
}

function endedLine(kind: WhereKind, outing: WhereOuting, name: string): StripLine {
  if (kind === 'yours' || kind === 'knock') return { lead: `${name} headed home.`, place: null, tail: '' }
  if (outing.activity === 'wedding') return mapped('Married today at ', outing, '.')
  if (outing.activity === 'big-day' && outing.place.title) return { lead: sentence(`Headed home from ${outing.place.title}`), place: null, tail: '' }
  return { lead: sentence(`Headed home from ${kind === 'theirs' ? `${name}'s place` : outing.place.name}`), place: null, tail: '' }
}

/** The place linked to the map, unless it isn't on it (a wedding venue in a city the app doesn't know). */
function mapped(lead: string, outing: WhereOuting, tail: string): StripLine {
  if (outing.place.id.startsWith('~')) return { lead: `${lead}${outing.place.name}`, place: null, tail }
  return { lead, place: { id: outing.place.id, name: outing.place.name }, tail }
}

function sentenceStart(words: string): string {
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** A full stop, unless the words already end in one ("Power Plant Live!", "Pastries & Co."). */
function sentence(words: string): string {
  return /[.!?]$/.test(words) ? words : `${words}.`
}

function liveLine(kind: WhereKind, outing: WhereOuting, name: string): StripLine {
  const tail = ON_THE_MOVE.has(outing.scene?.kind ?? '') ? '' : ` until ${timeText(outing.until_time)}`
  if (kind === 'out') return outLine(outing, tail)
  if (kind === 'theirs') return { lead: `At ${name}'s place`, place: null, tail }
  if (kind === 'knock' && outing.not_now) return { lead: `${name} dropped by and is at your place`, place: null, tail }
  return { lead: `${name} is at your place`, place: null, tail }
}

/** Out together somewhere in town. */
function outLine(outing: WhereOuting, tail: string): StripLine {
  // On the bus, on the way somewhere, outside a place: where the chat took them (companion/life/scene_now.py).
  if (outing.place.label) return { lead: sentenceStart(outing.place.label), place: null, tail, clip: true }
  // Dinner at their family's home (companion/life/their_people.py) isn't on the map.
  if (outing.place.kind === 'family-home') return { lead: `Together at ${outing.place.name}`, place: null, tail }
  // Your wedding (companion/life/wedding.py).
  if (outing.activity === 'wedding') return mapped('Your wedding at ', outing, tail)
  // A big day in their circle (companion/life/big_days.py): "At Leo's wedding at Druid Hill Park".
  if (outing.activity === 'big-day' && outing.place.title) return mapped(`At ${outing.place.title} at `, outing, tail)
  // Moving on to a second place soon (companion/life/onward.py): "Together at Lupa until 9:00 PM, then The Owl Bar".
  const then = outing.next && !outing.next.place.id.startsWith('~') ? { id: outing.next.place.id, name: outing.next.place.name } : null
  return { lead: 'Together at ', place: { id: outing.place.id, name: outing.place.name }, tail: then ? `${tail}, then ` : tail, then }
}

/** After a meetup: "Sett is driving home, back around 6:10 PM", the time kept with its words on a phone. */
export function headingLine(heading: WhereHeading, name: string): StripLine {
  return { lead: `${name} is ${heading.words}`, place: null, tail: `, back\u00a0around\u00a0${timeText(heading.back)}` }
}

/** A weekend visit: who is staying with whom, and until when ("until Sun, Oct 18"); away together, "Away with Mira in Lisbon until Mon, Oct 19". */
export function visitLine(visit: WhereVisit, name: string): StripLine {
  const tail = ` until ${dayText(visit.end_date)}`
  if (visit.direction === 'to-you') return { lead: `${name} is staying with you`, place: null, tail }
  if (visit.direction === 'together') return { lead: `Away with ${name.split(' ')[0]} ${visit.prep ?? 'in'} ${visit.city_name}`, place: null, tail }
  return { lead: `Staying with ${name} in ${visit.city_name}`, place: null, tail }
}

/** Living together: home together of an evening, with Heading out; or you out for a while, with I'm home. Only
 * when nothing else (a call, a visit, an outing) is on the strip. */
export function homeLine(where: WhereState | undefined, name: string): { lead: string; action: 'out' | 'home'; label: string } | null {
  if (!where?.home || where.call || where.visit || where.outing) return null
  if (where.home.status === 'out') return { lead: where.home.they_home === false ? "You're out." : `You're out. ${name}'s at home.`, action: 'home', label: "I'm home" }
  return { lead: `Home together with ${name}`, action: 'out', label: 'Heading out' }
}

/** What the strip says about a call, in the era's words (the telephone in 1925, a scrying glass in Camelot); how long
 * it has been on is ticked by the strip itself (callClock). */
export function callLine(call: WhereCall, name: string, words: EraWords = MODERN_WORDS): StripLine {
  const line = (lead: string, tail = '') => ({ lead, place: null, tail })
  if (call.status === 'on') return { ...line(say(words, 'call_on', name)), short: say(words, 'call_on_short', name) }
  if (call.status === 'ringing') return line(say(words, 'call_ringing', name))
  if (call.status === 'ended') return line(say(words, 'call_ended'), call.started_at && call.ended_at ? ` after ${minutesText(Date.parse(call.ended_at) - Date.parse(call.started_at))}.` : '.')
  if (call.status === 'declined') return line(say(words, 'call_declined', name))
  return line(say(words, call.direction === 'you' ? 'call_unanswered' : 'call_missed', name))
}

export function callActions(call: WhereCall | null | undefined, words: EraWords = MODERN_WORDS): CallAction[] {
  if (!call) return []
  // Answer last, nearest the thumb, as phones do.
  if (call.status === 'ringing') return [{ action: 'decline', label: 'Decline' }, { action: 'answer', label: 'Answer' }]
  if (call.status === 'on') return [{ action: 'end', label: say(words, 'call_end') }]
  if (call.status === 'missed' && call.direction === 'them') return [{ action: 'call', label: say(words, 'call_back') }]
  return []
}

/** "12 minutes", "1 minute", "less than a minute": how long a call that ended lasted. */
export function minutesText(ms: number): string {
  const minutes = Math.round(ms / 60_000)
  return minutes < 1 ? 'less than a minute' : `${minutes} minute${minutes === 1 ? '' : 's'}`
}

/** "4:05", "1:02:09": how long a call has been on. */
export function callClock(ms: number): string {
  const seconds = Math.max(0, Math.floor(ms / 1000))
  const [hours, minutes, rest] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
  const two = (value: number) => String(value).padStart(2, '0')
  return hours ? `${hours}:${two(minutes)}:${two(rest)}` : `${minutes}:${two(rest)}`
}

/** Whether the header's Call button shows: apart, with no call on or ringing. */
export function canCall(where: WhereState | undefined): boolean {
  return !!where && where.state === 'apart' && where.call?.status !== 'ringing'
}

export function stripAction(where: WhereState | undefined): StripAction | null {
  const outing = where?.outing
  if (!where || !outing) return null
  if (outing.state === 'done') return outing.undo ? { action: 'undo', label: 'Undo' } : null
  if (where.kind === 'knock' && outing.not_now) return { action: 'home', label: 'Not now' }
  if (where.kind === 'yours' || where.kind === 'knock') return { action: 'home', label: 'Say goodbye' }
  return { action: 'home', label: leaveLabel(outing) }
}

/** Heading home from your own wedding reads oddly, so the long day ends with Call it a night, as does a big day; a
 * funeral ends plainly with Head home. */
function leaveLabel(outing: WhereOuting): string {
  return outing.activity === 'wedding' || (outing.activity === 'big-day' && !outing.place.quiet) ? 'Call it a night' : 'Head home'
}

/** Stay longer on the strip, beside Head home: under way, and their next hour is free. */
export function canStayLonger(where: WhereState | undefined): boolean {
  return where?.outing?.state === 'now' && Boolean(where.outing.longer_ok) && !where.outing.undo_move && !canBeBackAt(where)
}

/** Just after the chat took them somewhere else: Back to takes them back to where they were for a minute or two (companion/life/scene_now.py). */
export function canBeBackAt(where: WhereState | undefined): boolean {
  return where?.outing?.state === 'now' && Boolean(where.outing.scene?.back) && !where.outing.undo_move
}

/** Just moved on to a second place by themselves: Undo takes them back for a minute or two (companion/life/onward.py). */
export function canGoBack(where: WhereState | undefined): boolean {
  return where?.outing?.state === 'now' && Boolean(where.outing.undo_move)
}

/** Whether the chat writes in person now: texting habits like bursts stop while they are together, out or at
 * home, or face to face in the Story (companion/life/together.py `in_person`). */
export function inPerson(where: WhereState | undefined): boolean {
  return where?.state === 'together' || !!where?.story?.with
}

/** Whether the chat is a phone call now: replies are spoken, so bursts stop, and a reply read aloud plays by itself. */
export function onCall(where: WhereState | undefined): boolean {
  return where?.state === 'call'
}

/** "With you at Club Charles, in Story": the strip while time together in the Story is going on and nothing else
 * (a plan, a call, a visit) has the strip. Their chat is face to face for as long as it shows: the box to write in
 * says "Talk to", and their replies are told the two are together (companion/story_visits.py `now_text`). */
export function storyLine(where: WhereState | undefined): StripLine | null {
  const place = where?.story?.with?.place
  return place ? { lead: `With you at ${place}, in Story`, place: null, tail: '' } : null
}

/** The outing strip's way into the Story while its plan is under way where the Story can go: 'back' once the story
 * is there with them, else 'play' ("play it out in Story", as Today says it). */
export function storyLink(where: WhereState | undefined): 'back' | 'play' | null {
  const story = where?.story
  if (!story?.plan || story.plan !== where?.outing?.id || where.outing.state !== 'now') return null
  return story.with ? 'back' : 'play'
}

/** Together or on a call: texting habits like bursts stop. */
export function notTexting(where: WhereState | undefined): boolean {
  return inPerson(where) || onCall(where)
}

/** The Getting together slider's steps (Settings > Realism, companion/life/together.py). */
export const TOGETHER_LEVELS = [
  { label: 'Only when you ask', hint: 'They never suggest meeting up, ask you over or call on their own. Ask them and they still come or pick up when they can.' },
  { label: 'Now and then', hint: 'Once in a while they suggest meeting up, ask you over or call. Nobody turns up at your door unannounced.' },
  { label: 'True to life', hint: 'They suggest meeting up, ask you over and call about as often as real friends do (more when they live far away), and someone close who lives nearby sometimes knocks unannounced. Never in your quiet hours.' },
  { label: 'Often', hint: 'They want to see and hear from you a lot: plans most weeks, invitations over, calls, and close companions in your city dropping by more often. Never in your quiet hours.' },
]

/** The Moving on slider's steps (Settings > Realism, companion/life/onward.py): how often a meetup moves on to a second place nearby. */
export const ONWARD_LEVELS = [
  { label: 'Never', hint: 'A meetup ends where it started. Ask in the chat while you are out and they still go on somewhere with you.' },
  { label: 'Now and then', hint: 'About one meetup in five moves on to a second place nearby when the first one ends.' },
  { label: 'True to life', hint: 'About two in five move on, more often when the first place closes for the night: dinner, then drinks around the corner.' },
  { label: 'Often', hint: 'Most meetups move on to a second place, as long as they have the time after.' },
]

/** The Moments when you're out slider's steps (Settings > Realism, companion/life/out_moments.py): how often the world drops a small moment into time together in person. */
export const MOMENT_LEVELS = [
  { label: 'Off', hint: 'Dates hold only what the two of you say and do.' },
  { label: 'Now and then', hint: 'A moment on some long dates, gentle ones only.' },
  { label: 'True to life', hint: 'About one on an hour-long date, and close to certain on a two-hour one.' },
  { label: 'Eventful', hint: 'More often, up to one an hour, with more people walking in.' },
]
