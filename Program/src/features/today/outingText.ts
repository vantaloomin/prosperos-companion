/** Going out with the user and trips away (companion/life/outings.py, trips.py): types and wording for Today and chat. */
import { calendarDay } from '../../when.ts'

export const TOGETHER_KEY = ['outings']

export type OutingState = 'planned' | 'now' | 'done' | 'cancelled'
/** A pastime together (companion/life/hobbies.py) carries the pastime itself under `hobby`. */
export interface OutingHobby { id: string; label: string; session: string; together: string; event: string | null; picture: string }
/** Meeting their people (companion/life/their_people.py): who comes, and whether it is the first time you meet them. */
export interface OutingPerson { id: string; name: string; role: string }
/** A big day in their circle (companion/life/big_days.py): `title` names it ("Leo's wedding"), `gift` is what they bring, `own` marks their own day (their wedding, graduation or retirement party), and `standing_up` their own wedding, where the user stands up with them. */
export interface OutingPlace { id: string; name: string; kind: string; neighborhood: string; summary: string; cost: string; cuisine: string; city: string; hobby?: OutingHobby | null; people?: OutingPerson[]; kids?: Pick<OutingPerson, 'name' | 'role'>[]; first?: boolean; /** A dinner at someone's home moved to midday in chat (companion/life/plan_meals.py). */ meal?: 'lunch'; label?: string; big_day?: string; title?: string; event?: string; gift?: string | null; standing_up?: boolean; own?: boolean; quiet?: boolean
  /** The storyline the user is part of that this plan came from (companion/life/shared_storylines.py). */
  storyline?: string }
export interface Outing {
  id: string; local_date: string; at_time: string; until_time: string; activity: string; asked_date: string | null
  place: OutingPlace; named: boolean; cost: number; cost_text: string; state: OutingState; rolls: number
  ended_at: string | null; undo: boolean
  /** Turned down in chat (companion/life/calling_off.py): can't come, or not sure. */ called_off_how?: 'off' | 'unsure' | null
  /** Go now: later today, and they are free now. Stay longer: under way, and their next hour is free. */
  early?: boolean; longer_ok?: boolean
  /** An evening out with a child of yours at home: who is watching them that night (companion/life/our_child.py). */
  sitter?: { text: string; cost: number } | null
  /** Second location (companion/life/onward.py): the place they move on to and when, shown once the move is near;
   * where they came from once they moved on; `undo_move` just after an automatic move. */
  next?: OutingNext | null; came_from?: { name: string; activity: string; neighborhood: string } | null; undo_move?: boolean
  /** When they moved on to where they are now ('21:00'). */ moved_at?: string
  /** The scene keeps up (companion/life/scene_now.py): the chat took them somewhere ('place', 'yours', 'theirs', or on
   * the move: 'transit', 'way', 'there', 'outside'); `back` for a minute or two after, to be back at `to`. */
  scene?: OutingScene | null
  /** Under way somewhere the Story can go: it can be played there as a scene (companion/story_plans.py). */
  story?: boolean
  /** Moments when you're out (companion/life/out_moments.py): the small moments the world dropped in, oldest first. */
  moments?: OutingMoment[]
}
/** `time` is the hour on the plan's own clock (the companion's), like `at_time`. `chance` (how likely a moment was by then) and `odds` (this one's own) only with Hidden values > odds on. */
export interface OutingMoment { id: string; text: string; tone: 'plain' | 'lucky' | 'mishap'; at: string; time: string; chance?: number; odds?: number }
export interface OutingScene { back: boolean; to: string; kind: string }
export interface OutingNext { place: OutingPlace; activity: string; at: string; asked: boolean }
/** `visit` marks a weekend visit with the user across the distance (companion/life/long_distance.py): 'to-you' when they come to stay with you, 'host' when you go to stay with them; 'together' for a trip away together (companion/life/away_together.py); '' for a trip of their own. `undo` is true for a visit called off (or `removed`, taken off as never planned) a little while ago, `home_undo` for a trip together just cut short. `away` says how a trip together travels ('plane', 'steamship', 'tram') and its preposition ('in Lisbon', 'on the garden deck'). */
export interface Trip {
  id: string; start_date: string; end_date: string; city_id: string; city_name: string; kind: 'getaway' | 'family'
  company: { id: string; name: string; role: string } | null; landmark: { name: string; summary: string } | null
  sunny: boolean; cost_text: string; state: OutingState; postcard_message_id: string | null
  visit: '' | 'to-you' | 'host' | 'together'; undo: boolean; home_undo?: boolean; removed?: boolean
  away?: { prep: string; by: string; hours: number } | null
}
export interface Together { outings: Outing[]; trips: Trip[] }

const WHAT: Record<string, string> = {
  dinner: 'Dinner', 'lunch-out': 'Lunch', coffee: 'Coffee', drinks: 'Drinks', show: 'A show', museum: 'A few hours',
  walk: 'A walk', market: 'A look around', 'dinner-in': 'Dinner', hobby: 'A pastime',
  // Visits (companion/life/together.py).
  'visit-in': 'Time together', 'visit-yours': 'A visit', 'dinner-yours': 'Dinner',
  // Joining you where you are (companion/life/joining.py).
  'meet-up': 'Time together',
  // Meeting their people (companion/life/their_people.py).
  'meet-family': 'Family dinner', 'meet-friends': 'Drinks with friends',
  // Engagement and wedding (companion/life/wedding.py).
  wedding: 'Your wedding',
  // Big days in their circle (companion/life/big_days.py), named by their own title.
  'big-day': 'A big day',
}

/** "Thu, Oct 8" from a local date. */
export function dayText(iso: string): string {
  return calendarDay(iso, { weekday: true })
}

/** "7:00 PM" from "19:00", in the user's own clock style, kept on one line. */
export function timeText(hhmm: string): string {
  const [hours, minutes] = hhmm.split(':').map(Number)
  const text = new Date(Date.UTC(2000, 0, 1, hours, minutes)).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit', timeZone: 'UTC' })
  // A no-break space, so "7:00" and "PM" never land on different lines.
  return text.replace(/\s/gu, '\u00a0')
}

/** "Dinner", "Family lunch" once a dinner at someone's home was moved to midday. */
function whatText({ activity, place }: Pick<Outing, 'activity' | 'place'>): string | undefined {
  const named: string | undefined = WHAT[activity]
  return place.meal === 'lunch' ? named?.replace('Dinner', 'Lunch').replace('dinner', 'lunch') : named
}

/** "Dinner at Ouzo Bay"; once the chat took them somewhere the map doesn't know, where they are, as the chat strip
 * says it: "On the way to the harbor", "On the bus" (companion/life/scene_now.py). */
export function outingTitle(outing: Pick<Outing, 'activity' | 'place'>): string {
  if (outing.place.label) return outing.place.label.charAt(0).toUpperCase() + outing.place.label.slice(1)
  if (outing.activity === 'hobby' && outing.place.hobby) return `${outing.place.hobby.label} at ${outing.place.name}`
  if (outing.activity === 'big-day' && outing.place.title) return outing.place.title
  const what = whatText(outing)
  if (outing.place.kind === 'your-home') return `${what ?? 'A visit'} at your place`
  return `${what ?? 'Out'} at ${outing.place.name}`
}

// A cuisine that already names the kind of place ("irish pub") stands alone.
const PLACE_WORDS = /\b(?:pub|bar|cafe|café|bakery|diner|grill|tavern|bistro|brewery|deli|pizzeria|steakhouse|taqueria|izakaya|trattoria)$/

// Cuisines whose hyphen is part of the name ("Tex-Mex", not "Tex mex").
const JOINED: Record<string, string> = {
  'tex-mex': 'Tex-Mex', 'pan-asian': 'pan-Asian', 'asian-american': 'Asian-American', 'chinese-american': 'Chinese-American',
  'irish-american': 'Irish-American', 'creole-italian': 'Creole-Italian', 'greek-turkish': 'Greek-Turkish', 'latin-asian': 'Latin-Asian',
}

// Their place for dinner or a visit, and the user's own (companion/life/together.py).
const HOMES: Record<string, string> = { home: 'Their place', 'your-home': 'Your place', 'family-home': 'Family home' }

/** "Greek restaurant in Harbor East", "Irish pub in Canton", "Tex-Mex restaurant in Fells Point". */
export function placeLine(place: OutingPlace): string {
  if (place.kind === 'spot') return place.city ? `Somewhere in ${place.city}` : 'Somewhere nearby'
  const home = HOMES[place.kind]
  if (home) return place.neighborhood ? `${home}${place.kind === 'family-home' ? ',' : ' in'} ${place.neighborhood}` : home
  const cuisine = JOINED[place.cuisine] ?? place.cuisine.replace(/-/g, ' ')
  const kind = !cuisine ? place.kind : PLACE_WORDS.test(cuisine) ? cuisine : `${cuisine} ${place.kind}`
  const text = place.neighborhood ? `${kind} in ${place.neighborhood}` : kind
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Where an outing is, for Today: a big day names its own venue ("Unity Temple, Oak Park"), like the chat strip does;
 * anything else reads as the kind of place (placeLine). */
export function outingPlace(outing: Pick<Outing, 'activity' | 'place'>): string {
  if (outing.place.kind === 'scene') return ''  // Where the chat took them: the title already says it.
  if (outing.activity !== 'big-day') return placeLine(outing.place)
  const name = outing.place.name.charAt(0).toUpperCase() + outing.place.name.slice(1)
  return outing.place.neighborhood ? `${name}, ${outing.place.neighborhood}` : name
}

/** "With Ana (mom), Rui (dad) and Leo (brother)", for meeting their people, the companion's own kids first ("With Leo
 * (son, 6), Edward (close friend) and Tamika (friend)"); '' for any other outing. Once the evening is over, the first
 * meeting is told as past. */
export function peopleLine(place: OutingPlace, state?: OutingState): string {
  const people = [...(place.kids ?? []), ...(place.people ?? [])].map((person) => `${person.name} (${person.role})`)
  if (!people.length) return ''
  const list = people.length === 1 ? people[0] : `${people.slice(0, -1).join(', ')} and ${people[people.length - 1]}`
  const first = state === 'done' ? ', the first time you met' : ', meeting you for the first time'
  return `With ${list}${place.first ? first : ''}`
}

/** A big day: the user's part in it and the gift. "You're Mira's plus-one. They're bringing a teapot." or, at their
 * own wedding, "You're in Mira's wedding party.", or at a funeral "You're going with Mira."; told as past once it is
 * over. '' for any other outing. */
export function bigDayLine(outing: Pick<Outing, 'activity' | 'place' | 'state'>, name: string): string {
  if (outing.activity !== 'big-day') return ''
  const done = outing.state === 'done'
  const part = bigDayPart(outing.place, done, name)
  const verb = outing.place.quiet ? (done ? 'They sent' : "They're sending") : (done ? 'They brought' : "They're bringing")
  const gift = outing.place.gift ? ` ${verb} ${outing.place.gift}.` : ''
  return `${part}${gift}`
}

/** The user's part in a big day, now or once it is over. */
function bigDayPart(place: OutingPlace, done: boolean, name: string): string {
  if (place.standing_up) return done ? `You were in ${name}'s wedding party.` : `You're in ${name}'s wedding party.`
  if (place.own) return done ? `You were there for ${name}.` : `You're there for ${name}.`
  if (place.quiet) return done ? `You went with ${name}.` : `You're going with ${name}.`
  return done ? `You went as ${name}'s plus-one.` : `You're ${name}'s plus-one.`
}

/** When it is, and who picked the place. */
export function outingWhen(outing: Outing, name: string): string {
  // After moving on to a second place, when they got there (Iris, 2026-11-03).
  const when = `${dayText(outing.local_date)}, ${timeText(outing.moved_at ?? outing.at_time)}`
  const moved = outing.asked_date && outing.asked_date !== outing.local_date ? ` (${dayText(outing.asked_date)} didn't work for ${name})` : ''
  return `${when}${moved}`
}

/** Where a plan's card sits on Today, for a storyline's "See the plan". */
export function outingAnchor(id: string): string {
  return `outing-${id}`
}

export const OUTING_STATES: Record<OutingState, string> = { planned: 'Coming up', now: 'Out now', done: 'Done', cancelled: 'Called off' }

/** Only what changed from the companion's own pick, and what it cost once it is over. */
export function outingNote(outing: Outing, name: string): string {
  if (outing.state === 'cancelled') return ''
  if (outing.state === 'done') return outing.cost_text ? outing.cost_text.replace(/^You paid/, `${name} paid`) : ''
  if (outing.named) return 'You picked the place.'
  return outing.rolls > 0 ? 'You asked for somewhere else.' : ''
}

/** A moment's odds, for "Why it went this way": how likely any moment was by then, and this one of those that fit. */
export function momentOdds(moment: Pick<OutingMoment, 'chance' | 'odds'>): string {
  const percent = (odds: number) => (odds < 0.01 ? 'under 1%' : `${Math.round(odds * 100)}%`)
  return `A moment was ${percent(moment.chance ?? 0)} likely by then. Of the ones that fit the place and the hour, this one was ${percent(moment.odds ?? 0)}.`
}

/** Moving on to a second place: "Then drinks at The Owl Bar, around 9:00 PM.", or "Came over from Lupa." once there;
 * on the move after the chat took them off, "Left Lupa." (companion/life/scene_now.py). */
export function onwardLine(outing: Pick<Outing, 'state' | 'next' | 'came_from' | 'scene'>): string {
  if (outing.state !== 'now') return ''
  if (outing.next) return `Then ${(WHAT[outing.next.activity] ?? 'on').toLowerCase()} at ${outing.next.place.name}, around ${timeText(outing.next.at)}.`
  if (!outing.came_from) return ''
  return onTheMove(outing) ? `Left ${outing.came_from.name}.` : `Came over from ${outing.came_from.name}.`
}

/** On the bus, on the way somewhere, outside a place (companion/life/scene_now.py): no "until" while they are on the
 * move, as on the chat strip (Iris, 2026-11-10). */
export function onTheMove(outing: Pick<Outing, 'scene'>): boolean {
  return ['transit', 'way', 'outside'].includes(outing.scene?.kind ?? '')
}

/** How meeting up works, so nobody waits for a "Go there" button that never comes: at the time they are simply there
 * together, and the chat is where it happens. '' once it is over or called off. */
export function meetLine(outing: Pick<Outing, 'state' | 'until_time' | 'scene'>): string {
  const until = outing.until_time ? ` until ${timeText(outing.until_time)}` : ''
  if (outing.state === 'planned') return `No need to go anywhere. When it's time, you'll be there together, and the chat turns face to face${until}.`
  if (outing.state === 'now' && onTheMove(outing)) return "You're together now."
  if (outing.state === 'now') return until ? `You're there together${until}.` : `You're there together now.`
  return ''
}

/** An item the user just changed, shown collapsed with Undo: "Called off." or "Headed home." */
export function undoText(outing: Outing): string {
  if (!outing.undo) return ''
  if (outing.state === 'cancelled' && outing.called_off_how === 'unsure') return "Called off, since you weren't sure."
  return outing.state === 'cancelled' ? 'Called off.' : outing.state === 'done' ? 'Headed home.' : ''
}

/** "Sat, Oct 17 – Sun, Oct 18". */
export function tripDays(trip: Pick<Trip, 'start_date' | 'end_date'>): string {
  return `${dayText(trip.start_date)} – ${dayText(trip.end_date)}`
}

/** "A weekend in New York with Dana", "Visiting Mom in Chicago"; a visit, "Mira comes to stay with you", "You stay with Mira in Chicago"; away together, "Away in Lisbon with Mira". */
export function tripTitle(trip: Trip, name = ''): string {
  if (trip.visit) return visitTitle(trip, name)
  const nights = (Date.parse(trip.end_date) - Date.parse(trip.start_date)) / 86_400_000
  const length = nights >= 2 ? 'A long weekend' : 'A weekend'
  if (trip.kind === 'family' && trip.company) return `Visiting ${trip.company.name} in ${trip.city_name}`
  return `${length} in ${trip.city_name}${trip.company ? ` with ${trip.company.name}` : ''}`
}

function visitTitle(trip: Trip, name: string): string {
  if (trip.visit === 'to-you') return `${name} comes to stay with you`
  if (trip.visit === 'host') return `You stay with ${name} in ${trip.city_name}`
  return `Away ${trip.away?.prep ?? 'in'} ${trip.city_name} with ${name || 'them'}`
}

/** How a trip together gets there, when it is worth saying: "By plane", "By steamship"; nothing for a tram or lift ride on a ship. */
export function tripTravel(trip: Trip): string {
  const by = trip.visit === 'together' ? trip.away?.by : ''
  return by && by !== 'tram' && by !== 'lift' ? `By ${by}` : ''
}

/** A trip away together under way, for the Now card: "Away in Lisbon until Thu". */
export function awayNowLine(trip: Trip | null): string | undefined {
  if (!trip) return undefined
  return `Away ${trip.away?.prep ?? 'in'} ${trip.city_name} until ${dayText(trip.end_date).split(',')[0]}`
}

/** Trips away together: the one under way (the Now card) and those still to come or just called off (Coming up). */
export function awayTrips(trips: Trip[]): { now: Trip | null; coming: Trip[] } {
  const together = shown(trips).filter((trip) => trip.visit === 'together')
  return { now: together.find((trip) => trip.state === 'now') ?? null, coming: together.filter((trip) => trip.state === 'planned' || trip.state === 'cancelled') }
}

/** What Today lists: everything but what was called off, unless it can still be undone. */
export function shown<T extends { state: OutingState; undo?: boolean }>(items: T[]): T[] {
  return items.filter((item) => item.state !== 'cancelled' || item.undo)
}
