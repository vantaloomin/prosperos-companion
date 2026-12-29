import type { StoryAround, StoryCompanion, StoryMessage, StoryPerson, StoryPlace, StoryPlan, StoryScene, StoryToFind, StoryUsual, StoryWith } from '../../types'
import { DAYS } from '../character/schedule.ts'
import { timeText } from '../today/outingText.ts'

/** The parts of a local time ("2026-11-26T20:06"), which is the city's own clock with no offset. */
function parts(localTime: string): { day: Date; clock: string } {
  const [day, time] = localTime.split('T')
  const [year, month, date] = day.split('-').map(Number)
  const [hour, minute] = time.split(':').map(Number)
  return { day: new Date(Date.UTC(year, month - 1, date)), clock: `${hour % 12 || 12}:${String(minute).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}` }
}

const dayText = (day: Date, options: Intl.DateTimeFormatOptions) => day.toLocaleDateString('en-US', { ...options, timeZone: 'UTC' })

/** "Tuesday, 9:40 AM" from the scene's local time. */
export function sceneTime(localTime: string): string {
  const { day, clock } = parts(localTime)
  return `${dayText(day, { weekday: 'long' })}, ${clock}`
}

/** "Thursday, November 26 · 8:06 PM" under a chapter's number: when its first line was written. */
export function chapterWhen(localTime: string): string {
  const { day, clock } = parts(localTime)
  return `${dayText(day, { weekday: 'long', month: 'long', day: 'numeric' })} · ${clock}`
}

/** "8:06 PM" on a line. On a later day than its chapter began (played past midnight) it says which: "Fri 12:10 AM". */
export function lineTime(localTime: string, began?: string): string {
  const { day, clock } = parts(localTime)
  return began && began.slice(0, 10) !== localTime.slice(0, 10) ? `${dayText(day, { weekday: 'short' })} ${clock}` : clock
}

/** Whether chapters have headings yet: once the story has a second chapter, written or waiting. A book with one
 * chapter needs no number (Iris). */
export function numbered(chapters: { number: number }[], next: unknown): boolean {
  return !!next || chapters.some((chapter) => chapter.number > 1)
}

const COUNTS = ['', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']

const IRREGULAR: Record<string, string> = { man: 'men', woman: 'women', person: 'people', child: 'children' }
// Words that end the role and start what follows it: "a head chef| at Joe's", "a neighbor| waiting for the bus".
const AFTER_ROLE = /^(.+?)((?: (?:from|at|of|in|on|with|near|by|for|who|that|behind|outside|inside|[a-z]+ing)\b|,).*)?$/

function plural(word: string): string {
  if (IRREGULAR[word]) return IRREGULAR[word]
  if (/(s|sh|ch|x|z)$/.test(word)) return `${word}es`
  return /[^aeiou]y$/.test(word) ? `${word.slice(0, -1)}ies` : `${word}s`
}

/** "head chef at Joe's" -> "head chefs at Joe's": the role's last word, its head noun, takes the plural. */
function pluralRole(phrase: string): string {
  const [, role, rest = ''] = AFTER_ROLE.exec(phrase) ?? [phrase, phrase, '']
  const words = role.split(' ')
  return [...words.slice(0, -1), plural(words[words.length - 1])].join(' ') + rest
}

/** Unnamed people who read the same are counted: three of "a local from Canton" are "three locals from Canton". */
export function grouped(around: string[]): string[] {
  const counts = new Map<string, number>()
  for (const who of around) counts.set(who, (counts.get(who) ?? 0) + 1)
  return [...counts.entries()].flatMap(([who, count]) => {
    const unnamed = /^(?:an?|the) (.+)$/.exec(who)
    if (count === 1) return [who]
    if (!unnamed) return Array<string>(count).fill(who)
    return [`${COUNTS[count] ?? count} ${pluralRole(unnamed[1])}`]
  })
}

/** "Nobody you would notice is here.", "The barista is here.", "A regular and two neighbors are here."; at the
 * user's own home, where there are no passers-by, "It's just you."; at a companion's, "Sett isn't in." */
export function aroundText(around: string[], home = false, host: string | null = null): string {
  if (!around.length && host) return `${host} isn't in.`  // At a companion's home (companion/story_homes.py).
  if (!around.length) return home ? "It's just you." : 'Nobody you would notice is here.'
  const names = grouped(around).map((who, index) => index ? who : who[0].toUpperCase() + who.slice(1))
  const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
  return `${list} ${around.length === 1 ? 'is' : 'are'} here.`
}

/** The plan being played, short enough to keep its time on a phone: "Dinner with Mira until 9 PM". */
function planBrief(plan: StoryPlan): string {
  return `${plan.what[0].toUpperCase()}${plan.what.slice(1)} with ${plan.name} until ${timeText(plan.until).replace(':00', '')}`
}

/** That line on a phone, in two parts, so a long name is cut short and the time never is. */
export function planParts(plan: StoryPlan): [string, string] {
  const line = planBrief(plan)
  const cut = line.lastIndexOf(' until ')
  return [line.slice(0, cut), line.slice(cut + 1)]
}

/** The bar's second line: "Thu 11:15 AM · Overcast, high 42°F · Jennifer is here". A plan being played says who and
 * until when. It comes first, as who is here does on a phone, since a full line is cut short at its end. */
export function barText(scene: Pick<StoryScene, 'local_time' | 'weather_brief' | 'plan' | 'around' | 'place'>, phone: boolean): string {
  const { day, clock } = parts(scene.local_time)
  const who = (scene.plan ? planBrief(scene.plan) : aroundText(scene.around, scene.place.home, scene.place.host_name)).replace(/\.$/, '')
  const time = `${dayText(day, { weekday: 'short' })} ${clock}`
  return (phone || scene.plan ? [who, time, scene.weather_brief] : [time, scene.weather_brief, who]).filter(Boolean).join(' · ')
}

/** The city's places by neighborhood, for the place picker. */
export function placeGroups(places: StoryPlace[]): [string, StoryPlace[]][] {
  const groups = new Map<string, StoryPlace[]>()
  for (const place of places) groups.set(place.neighborhood, [...(groups.get(place.neighborhood) ?? []), place])
  return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b))
}

/** "Lupa, Fells Point, Baltimore"; "Your home, Canton, Baltimore", or without the neighbourhood where there is none. */
export function whereText(scene: Pick<StoryScene, 'place' | 'city'>): string {
  return [scene.place.name, scene.place.neighborhood, scene.city.name].filter(Boolean).join(', ')
}

/** The user's own home as the place picker's first choice while the story is there, so the picker says where they
 * are; null anywhere else ("Go home" is how to get there). */
export function homeChoice(scene: Pick<StoryScene, 'home'>): { id: string; name: string } | null {
  return scene.home?.here ? { id: scene.home.place_id, name: scene.home.name } : null
}

/** Where "Go home" goes, or null when there is nowhere to go: they are home already, or have no home in this world. */
export function goHome(scene: Pick<StoryScene, 'home'>): { city_id: string; place_id: string } | null {
  return scene.home && !scene.home.here ? { city_id: scene.home.city_id, place_id: scene.home.place_id } : null
}

/** "Inside: the back patio, the bar seats" */
export function spotsText(spots: string[]): string {
  return `Inside: ${spots.join(', ')}`
}

/** Who is at a place, after its name in the place picker: "Kindred", "Kindred and Zed", "Kindred and 3 others",
 * "2 people"; '' where nobody is. One name at most with others, since a phone cuts a longer choice off (Iris). */
export function whoIsThere(there?: StoryAround['places'][string]): string {
  if (!there) return ''
  const { names, others } = there
  if (!names.length) return others === 1 ? '1 person' : `${others} people`
  if (!others && names.length <= 2) return names.join(' and ')
  const rest = names.length - 1 + others
  return `${names[0]} and ${rest === 1 ? '1 other' : `${rest} others`}`
}

/** "The Blossom Glade (garden) · Kindred and 3 others", as the place picker lists a place. */
export function placeChoice(place: Pick<StoryPlace, 'name' | 'kind'>, there?: StoryAround['places'][string]): string {
  const who = whoIsThere(there)
  return `${place.name} (${place.kind})${who && ` · ${who}`}`
}

const listed = (items: string[]) => (items.length > 1 ? `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}` : items[0] ?? '')

/** "Mon, Wed and Fri–Sun, 7:30 AM–10:30 AM", "every day, 6:00 PM–9:00 PM". The hours stay on one line. */
export function usualWhen(usual: StoryUsual): string {
  const runs: number[][] = []
  for (const day of usual.days) {
    const last = runs[runs.length - 1]
    if (last && last[last.length - 1] === day - 1) last.push(day)
    else runs.push([day])
  }
  const days = runs.flatMap((run) => (run.length > 2 ? [`${DAYS[run[0]]}–${DAYS[run[run.length - 1]]}`] : run.map((day) => DAYS[day])))
  return `${usual.days.length === 7 ? 'every day' : listed(days)}, ${timeText(usual.start)}\u2060–\u2060${timeText(usual.end)}`
}

/** Under where the story is, for the well-known people who are not here now: "Nocturne is usually here Mon and Wed, …" */
export function usuallyText(usually: StoryScene['usually']): string[] {
  return (usually ?? []).map((item) => `${item.name} is usually here ${usualWhen(item.usual)}.`)
}

/** "Met once · now working as the barista at The Daily Grind"; "Met 3 times · said yes · now …" once they said yes
 * to the user asking them out. */
export function personLine(person: StoryPerson): string {
  const times = person.meetings === 1 ? 'once' : person.meetings === 2 ? 'twice' : `${person.meetings} times`
  const where = person.place && !person.doing.includes(person.place.name) ? ` at ${person.place.name}` : ''
  return `Met ${times}${person.matched ? ' · said yes' : ''} · now ${person.doing}${where}`
}

/** "Now at the Scarred Wall", for someone the user could look for; "Now at home". */
export function findLine(person: StoryToFind): string {
  return person.place ? `Now at ${person.place.name}` : `Now ${person.doing}`
}

/** "Usually at the Scarred Wall Mon and Wed, 9:00 PM–11:30 PM", for someone who is nowhere the story can go now. */
export function usualLine(person: Pick<StoryPerson, 'place' | 'usual'> & { here?: boolean }): string {
  return person.usual && !person.place && !person.here ? `Usually at ${person.usual.place} ${usualWhen(person.usual)}` : ''
}

/** The plan being played where the story is: "Here with Mira for dinner, until 9:00 PM." */
export function planText(plan: StoryPlan): string {
  return `Here with ${plan.name} for ${plan.what}, until ${timeText(plan.until)}.`
}

/** The button beside a plan being played: the words their chat's strip ends it with (whereText.ts `leaveLabel`). */
export function leavePlan(plan: Pick<StoryPlan, 'long'>): 'Head home' | 'Call it a night' {
  return plan.long ? 'Call it a night' : 'Head home'
}

/** A reply of the Story as a shared moment to keep (KeepMoment.tsx): with the companions who were there for it,
 * whoever is open in Chat. A companion's own line is their moment and the narrator's telling everyone's (`picked`);
 * the user can change that. `on` is the day it was written once that is not today. Null with no companion there. */
export function momentRequest(line: Pick<StoryMessage, 'role' | 'speaker' | 'text' | 'local_time' | 'there'>, companions: { id: string; name: string }[], today: string): MomentRequest | null {
  if (line.role !== 'narrator' && line.role !== 'companion') return null
  const there = line.there.flatMap((id) => companions.filter((companion) => companion.id === id).map(({ name }) => ({ id, name })))
  if (!there.length || (line.speaker && there[0].id !== line.speaker)) return null
  const day = (line.local_time ?? '').slice(0, 10)
  return { text: line.text, there, picked: line.speaker ? [line.speaker] : there.map((companion) => companion.id), on: day && day < today ? day : '' }
}

export interface MomentRequest { text: string; there: { id: string; name: string }[]; picked: string[]; on: string }

/** "Yasuo will remember this.", "Yasuo and Sett will remember this." */
export function keptText(names: string[]): string {
  return `${listed(names)} will remember this.`
}

/** Whether nothing has been said since the story arrived where it is: the last line is the app's own. */
export function justArrived(messages: Pick<StoryMessage, 'role'>[]): boolean {
  const last = messages[messages.length - 1]
  return !!last && (last.role === 'scene' || last.role === 'cast')
}

/** Where the opening line and its button show, if at all: above an empty story, or under the lines that say who
 * came when a plan is under way here and nothing has been said since. */
export function openingPlace(story: { scene: { plan?: StoryPlan | null }; messages: Pick<StoryMessage, 'role'>[] }): 'top' | 'bottom' | null {
  if (story.scene.plan) return justArrived(story.messages) ? 'bottom' : null
  return story.messages.some((message) => message.role === 'user') ? null : 'top'
}

/** "Mira has gone.": the app's line when a companion leaves the scene (companion/story_cast.py), which then offers
 * their chat; so do the lines for parting ways, "You and Mira part ways." and "Mira goes back to work."
 * (companion/story_partings.py). Their id, or null for any other line. */
export function goneFrom(message: Pick<StoryMessage, 'role' | 'text' | 'speaker' | 'name'>): string | null {
  const lines = [`${message.name} has gone.`, `You and ${message.name} part ways.`, `${message.name} goes back to work.`]
  return message.role === 'cast' && message.speaker && lines.includes(message.text) ? message.speaker : null
}

/** The way back on the line that says where the story has just taken the user, when they did not mean to go
 * (companion/story_walk.py); null on every other line. */
export function stayLabel(message: Pick<StoryMessage, 'id'>, stay: StoryScene['stay']): string | null {
  if (!stay || stay.line !== message.id) return null
  return stay.home ? 'Stay at home' : `Stay at ${stay.name}`
}

/** Who comes along when the user goes somewhere else (companion/story_partings.py): everyone they are with who is
 * not at work, ticked as the app picked unless the user changed it (`changed`, by id). */
export function comingAlong(withYou: StoryWith[] | undefined, changed: Record<string, boolean>): (StoryWith & { ticked: boolean })[] {
  return (withYou ?? []).filter((item) => !item.working).map((item) => ({ ...item, ticked: changed[item.id] ?? item.coming }))
}

/** "Aphelios is working and stays here." for whoever the user is with who is at work here; '' with nobody. */
export function staysText(withYou: StoryWith[] | undefined): string {
  const names = (withYou ?? []).filter((item) => item.working).map((item) => item.name)
  if (!names.length) return ''
  const who = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
  return `${who} ${names.length === 1 ? 'is working and stays' : 'are working and stay'} here.`
}

/** A story's first open, before anything is said: "Your own story in Baltimore, told by a narrator.", or with a
 * companion "Play out a scene with Mira, anywhere in Baltimore." When their day has them nowhere the story can go,
 * the line says so: "Play out a scene anywhere in Baltimore. Mira isn't out right now." With a plan under way
 * (companion/story_plans.py) somewhere else it is the plan: "You and Mira are at Lupa now, for dinner." Where the
 * plan is, or the companion is already here, the scene's own line already says it, so there is none. */
export function openingText(scene: { city: { name: string }; plan?: StoryPlan | null }, companion?: StoryCompanion): string {
  if (scene.plan) return ''
  if (!companion) return `Your own story in ${scene.city.name}, told by a narrator.`
  if (companion.plan) return `You and ${companion.name} are at ${companion.plan.place} now, for ${companion.plan.what}.`
  if (companion.here) return ''  // The scene's own line already says "Mira is here."
  if (companion.place) return `Play out a scene with ${companion.name}, anywhere in ${scene.city.name}.`
  return `Play out a scene anywhere in ${scene.city.name}. ${companion.name} isn't out right now.`
}

/** What the first-open button says and the first line it sends for the user: finding the companion when the story
 * can go to them, else looking around. With a plan under way it says nothing for the user: "Go to Lupa" only goes
 * there, and "Start the scene" (`begin`) has the narrator open the scene the two are already in. A companion who is
 * already here gets the same "Start the scene": never "Find Mira" for someone standing right there. */
export function openingAction(companion?: StoryCompanion, plan?: StoryPlan | null): { label: string; line: string; find: string | null; begin?: boolean } {
  if (plan) return { label: 'Start the scene', line: '', find: null, begin: true }
  if (companion?.plan) return { label: `Go to ${companion.plan.place}`, line: '', find: companion.key }
  // Already here: nobody to look for. The narrator opens the scene the two are in, as with a plan.
  if (companion?.here) return { label: 'Start the scene', line: '', find: null, begin: true }
  if (!companion?.place) return { label: 'Look around', line: 'I look around.', find: null }
  return { label: `Find ${companion.name}`, line: `I look around for ${companion.name}.`, find: companion.key }
}

/** "Here with you", "Working here" for someone on shift where the story is (Iris, 2026-12-09), "Now at Club Charles"
 * (with the city when it is another one), "Asleep" or "Not out right now"; with a plan under way, "Here with you for dinner"
 * or "At Lupa for dinner with you". */
export function companionLine(companion: StoryCompanion, city: string): string {
  if (companion.here) return hereLine(companion)
  if (companion.asleep && !companion.plan) return 'Asleep'
  if (!companion.place) return 'Not out right now'
  if (companion.place.id.startsWith('~companion:') && !companion.plan) return 'At home now'
  if (companion.plan) return `At ${companion.place.name} for ${companion.plan.what} with you`
  return `Now at ${companion.place.name}${companion.city && companion.city !== city ? `, ${companion.city}` : ''}`
}

function hereLine(companion: StoryCompanion): string {
  if (companion.doing === 'at work here') return 'Working here'
  return companion.plan ? `Here with you for ${companion.plan.what}` : 'Here with you'
}

/** Who is writing while a sent line waits for its replies: the narrator first, then each companion in the scene
 * who has not answered it yet. */
export function writingText(messages: StoryMessage[], clientId: string, companions: { id: string; name: string }[]): string {
  const sent = messages.find((message) => message.client_id === clientId)
  const replies = sent ? messages.filter((message) => message.reply_to === sent.id && message.status === 'complete') : []
  const next = companions.find((companion) => !replies.some((reply) => reply.speaker === companion.id))
  return replies.some((reply) => reply.role === 'narrator') && next ? `${next.name} is answering…` : 'The narrator is writing…'
}

/** The user's latest line while its reply can still be told again or the line changed: nothing has come after it
 * but its own replies (companion/story_again.py). Going somewhere else puts the story past it. */
export function latestLine(messages: StoryMessage[]): StoryMessage | null {
  const last = messages[messages.length - 1]
  const line = [...messages].reverse().find((message) => message.role === 'user')
  return line && last && (last.id === line.id || last.reply_to === line.id) ? line : null
}

/** What the button under the story's newest reply says: Try again when a reply failed or never came (it writes what
 * is missing), Another reply when it is all there (it is told again in its place). */
export function againLabel(messages: StoryMessage[], line: StoryMessage): 'Try again' | 'Another reply' {
  const replies = messages.filter((message) => message.reply_to === line.id)
  return !replies.length || replies.some((reply) => reply.status === 'failed') ? 'Try again' : 'Another reply'
}

/** The pager beside Another reply: which telling of the latest reply is in the story, from 0, and how many there
 * have been (companion/story_again.py). Null while there is only the one. */
export function tellings(line: StoryMessage): [number, number] | null {
  return (line.versions ?? 1) > 1 ? [line.version ?? 0, line.versions ?? 1] : null
}

/** Beside Another reply, while the newest exchange holds a reply the service stopped at the "Longest reply" limit
 * (companion/story_cut.py; the reply itself was trimmed to its last full sentence). The words that lead up to
 * "longest reply limit", which links to its setting. It names whose reply it was unless that is the one read last. */
export function cutShort(messages: StoryMessage[], line: StoryMessage): string | null {
  const replies = messages.filter((message) => message.reply_to === line.id && message.status === 'complete' && (message.role === 'narrator' || message.role === 'companion'))
  const cut = replies.filter((reply) => reply.cut)
  if (!cut.length) return null
  if (cut.length > 1 || cut[0].id === replies[replies.length - 1].id) return 'Cut short at the'
  return cut[0].role === 'companion' ? `${cut[0].name}'s line was cut short at the` : "The narrator's reply was cut short at the"
}

/** The story while the latest line is answered again: its failed replies are gone at once, and with none failed all
 * of them, as the server does. `text` is the line's new words when it was edited. */
export function toldAgain(messages: StoryMessage[], line: StoryMessage, text?: string): StoryMessage[] {
  const failed = messages.some((message) => message.reply_to === line.id && message.status === 'failed')
  return messages.filter((message) => message.reply_to !== line.id || (failed && !text && message.status !== 'failed'))
    .map((message) => (message.id === line.id && text ? { ...message, text } : message))
}

/** Settings > Realism > When you try something (companion/story_attempts.py): how hard the world is on what you try
 * in your story, by fixed dice; Off leaves it to the narrator, as before. */
export const TRY_LEVELS = [
  { label: 'Off', hint: 'The narrator decides, and most things work.' },
  { label: 'Forgiving', hint: 'Most things work. Now and then one only half works.' },
  { label: 'True to life', hint: 'About half work outright. The rest half work, or don\'t.' },
  { label: 'Hard', hint: 'The world pushes back, and tries often fall short.' },
]

export const TRY_TIP = 'In Story, when you try something that might not work, fixed dice decide how it goes. Being careful helps, and so does your Persona page saying you know how. Another reply keeps the outcome.'
