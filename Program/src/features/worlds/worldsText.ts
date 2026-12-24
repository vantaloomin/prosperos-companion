import type { Persona, PersonaGender, World } from '../../types'

export const GENDERS: [PersonaGender, string][] = [['', 'Not said'], ['woman', 'A woman'], ['man', 'A man'], ['nonbinary', 'Nonbinary']]

/** A persona's own name, or '' when the user has not given one. The app never makes one up (Vanta, 2026-10-09). */
export function personaName(persona: Pick<Persona, 'name'> | null | undefined): string {
  return persona?.name.trim() ?? ''
}

/** How a persona is named on Worlds: their name, or a description of them while they have none (Iris). */
export function personaTitle(persona: Pick<Persona, 'name'>): string {
  return personaName(persona) || 'Your first persona'
}

/** A persona referred to inside a sentence or button: "New world for Sam", "New world for this persona". */
export function personaRef(persona: Pick<Persona, 'name'>): string {
  return personaName(persona) || 'this persona'
}

/** Which worlds a persona lives in, said only when another persona has the same name (Iris): "Grandport", or
 * "Grandport +1" with more worlds. '' when their name is theirs alone. */
export function worldTag(persona: Pick<Persona, 'id' | 'name'> & { worlds: Pick<World, 'name'>[] }, personas: Pick<Persona, 'id' | 'name'>[]): string {
  const name = personaName(persona)
  const twin = personas.some((other) => other.id !== persona.id && personaName(other) === name)
  if (!twin || !persona.worlds.length) return ''
  return persona.worlds.length > 1 ? `${persona.worlds[0].name} +${persona.worlds.length - 1}` : persona.worlds[0].name
}

/** The muted words after a persona's name on Worlds: "you, now", their world when it tells two of a name apart, or
 * both ("you, now · Baltimore"). */
export function personaSuffix(active: boolean, tag: string): string {
  return [active ? 'you, now' : '', tag].filter(Boolean).join(' · ')
}

/** A persona in a sentence, with their world when another persona shares the name: "Sam (Grandport)". */
export function personaRefTagged(persona: Pick<Persona, 'name'>, tag: string): string {
  return tag ? `${personaRef(persona)} (${tag})` : personaRef(persona)
}

/** The link and form for copying a persona into a world of their own: "Copy Sam to a new world". */
export function copyLabel(persona: Pick<Persona, 'name'>): string {
  return `Copy ${personaRef(persona)} to a new world`
}

/** What a copy is, above its city picker (Iris). */
export function copyNote(persona: Pick<Persona, 'name'>): string {
  const name = personaName(persona)
  const who = name ? `this ${name}` : 'this persona'
  return `${name ? `A second ${name}` : 'A second persona'} with the same details, starting over in a new world with new people. Your companions and history stay with ${who}, and changing one later leaves the other as it is.`
}

/** "Mira and Sally", "Mira, Sally and 2 more", or that nobody lives there yet. */
export function companionsLine(world: Pick<World, 'companions'>): string {
  const names = world.companions
  if (!names.length) return 'No companions yet'
  if (names.length === 1) return names[0]
  if (names.length <= 3) return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
  return `${names.slice(0, 2).join(', ')} and ${names.length - 2} more`
}

/** A world's name with the year it is there when it runs in a past year and its name doesn't say so already:
 * "Grandport · 2009"; "Back when · 2009" stays as it is. */
export function worldLabel(world: Pick<World, 'name' | 'year'>): string {
  return world.year && !world.name.includes(String(world.year)) ? `${world.name} · ${world.year}` : world.name
}

/** The world's name in the nav rail, where the year has a line of its own: "Back when · 1999" is "Back when". */
export function railName(world: Pick<World, 'name' | 'year'>): string {
  const suffix = ` · ${world.year}`
  return world.year && world.name.endsWith(suffix) && world.name.length > suffix.length ? world.name.slice(0, -suffix.length) : world.name
}

/** The label under the nav button: who the user is and where, with the year in a past world. */
export function whereLine(persona: Pick<Persona, 'name'> | null | undefined, world: Pick<World, 'name' | 'year'> | null | undefined): string {
  const name = personaName(persona)
  if (!world) return name
  return name ? `${name} · ${worldLabel(world)}` : worldLabel(world)
}

/** The badge on a world in a past year: the year it is there now, which moves on at New Year like any other. */
export function yearBadge(world: Pick<World, 'year'>): { text: string; label: string } | null {
  return world.year ? { text: String(world.year), label: `It's ${world.year} there` } : null
}

/** When a world was paused or left, in English: "2:15 PM" today, "Oct 30" this year, "Oct 30, 2025" before. */
export function pausedWhen(iso: string, now: Date): string {
  const when = new Date(iso)
  if (when.toDateString() === now.toDateString()) return when.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
  const year = when.getFullYear() === now.getFullYear() ? undefined : 'numeric'
  return when.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year })
}

type Standing = Pick<World, 'active' | 'paused' | 'paused_since' | 'away_since' | 'catches_up'>

/** The line under a world that isn't running right now: paused by the user since when, or left since when and what
 * going back does (tester, 1.3.0: leaving a world is not a pause). Null for the world the user is in, running, and for
 * a world never visited with nothing to catch up on (Iris): it never started. */
export function pausedNote(world: Standing, now: Date): string | null {
  if (world.paused) {
    const since = world.paused_since ? ` since ${pausedWhen(world.paused_since, now)}` : ''
    return `Paused${since}. Time ${world.active ? 'here' : 'there'} is skipped until you resume.`
  }
  if (world.active) return null
  const going = world.catches_up ? 'highlights fill in when you go back' : 'picks up where it left off'
  if (!world.away_since) return world.catches_up ? 'Highlights fill in when you go back' : null
  return `Last here ${pausedWhen(world.away_since, now)} · ${going}`
}

// "Start in a past year" goes back as far as Back when does (companion/world_year.py EARLIEST).
export const EARLIEST_YEAR = 1990
// The year the creator offers first: ten years back, so the decade shows, unless the user picks another.
const YEARS_BACK = 10

/** The years a new world can start in, latest first: last year back to 1990. */
export function pastYears(thisYear: number): number[] {
  return Array.from({ length: Math.max(thisYear - EARLIEST_YEAR, 0) }, (_, index) => thisYear - 1 - index)
}

export function defaultPastYear(thisYear: number): number {
  return Math.max(thisYear - YEARS_BACK, EARLIEST_YEAR)
}

export function initial(persona: Pick<Persona, 'name'> | null | undefined): string {
  return personaName(persona).slice(0, 1).toUpperCase()
}

/** The ages a persona can be: 18 to 120, and up to 5,000 for a long-lived kind (an elf, a dwarf). */
const YOUNGEST = 18
const OLDEST = 120
const OLDEST_LONG_LIVED = 5000

/** A typed age brought inside its range, with a line that says so when it moved. Blank stays blank: not said. */
export function fitAge(typed: string, longLived: boolean): { age: string; note: string } {
  const digits = typed.replace(/\D/g, '')
  if (!digits) return { age: '', note: '' }
  const oldest = longLived ? OLDEST_LONG_LIVED : OLDEST
  if (Number(digits) < YOUNGEST) return { age: String(YOUNGEST), note: `Set to ${YOUNGEST}, the youngest allowed.` }
  if (Number(digits) > oldest) return { age: String(oldest), note: longLived ? 'Set to 5,000, the oldest allowed.' : `Set to ${oldest}, the oldest unless you pick a long-lived kind.` }
  return { age: String(Number(digits)), note: '' }
}

/** The age to save: null for not said, undefined while what is typed is no age yet. */
export function ageToSave(typed: string): number | null | undefined {
  if (!typed) return null
  const age = Number(typed)
  return age >= YOUNGEST && age <= OLDEST_LONG_LIVED ? age : undefined
}

const DAYS_IN = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

/** The month and day of a birthday, "04-23"; the day is 0 until one is picked, and both are before there is one. */
export function birthdayParts(birthday: string): { month: number; day: number } {
  const [month, day] = birthday.split('-').map(Number)
  return { month: month || 0, day: day || 0 }
}

/** The days a month can have; February's 29th counts. */
export const daysIn = (month: number) => DAYS_IN[month - 1] ?? 0

/** The birthday from what is picked: '' with no month, "04-" while the day is still to pick. A day past the month's
 * end becomes its last. */
export function birthdayOf(month: number, day: number): string {
  if (!month) return ''
  return `${twoDigits(month)}-${day ? twoDigits(Math.min(day, daysIn(month))) : ''}`
}

const twoDigits = (value: number) => String(value).padStart(2, '0')
