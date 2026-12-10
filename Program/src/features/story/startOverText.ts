import type { StoryPerson } from '../../types'

/** Starting over with someone met in the Story (companion/story_forget.py): the two of them are strangers again.
 * Nothing asks for it, and nobody is picked until the user picks them. */
type Person = Pick<StoryPerson, 'role' | 'city' | 'meetings' | 'story_yes' | 'chapter'>

export const START_OVER_INTRO = "You'll be strangers again. They won't know your name or remember meeting you. They still live in town, and you can meet them again."

/** Everyone the user can start over with: the people met, apart from anyone who is a companion now. */
export function startOverChoices<T extends Pick<StoryPerson, 'companion_id'>>(people: T[]): T[] {
  return people.filter((person) => !person.companion_id)
}

/** The chapter that has just ended, for "Met in chapter 2": the one before the chapter waiting for its first line.
 * Null while chapters have no numbers on the page. */
export function endedChapter(next: { number: number } | null): number | null {
  return next ? next.number - 1 : null
}

/** The checklist in its groups: who was met in the chapter that just ended, then everyone met earlier. With no
 * chapter to go by, or everyone in one group, it is one list with no heading. */
export function startOverGroups<T extends Pick<Person, 'chapter'>>(people: T[], chapter: number | null): [string, T[]][] {
  const recent = chapter === null ? [] : people.filter((person) => person.chapter === chapter)
  if (!recent.length || recent.length === people.length) return [[recent.length ? `Met in chapter ${chapter}` : '', people]]
  return [[`Met in chapter ${chapter}`, recent], ['Met earlier', people.filter((person) => person.chapter !== chapter)]]
}

/** "barista, Baltimore · met 3 times · said yes": a yes given in the story goes with them, so the row says so. */
export function startOverLine(person: Pick<Person, 'role' | 'city' | 'meetings' | 'story_yes'>): string {
  const times = person.meetings === 1 ? 'once' : person.meetings === 2 ? 'twice' : `${person.meetings} times`
  return `${person.role}, ${person.city} · met ${times}${person.story_yes ? ' · said yes' : ''}`
}

const count = (people: number) => (people === 1 ? '1 person' : `${people} people`)

/** The button under the checklist: "Start over with 2 people". */
export function startOverLabel(picked: number): string {
  return picked ? `Start over with ${count(picked)}` : 'Start over'
}

/** The same inside Clear the pages, where the checklist is one part of a longer dialog (Iris). */
export const CLEAR_START_OVER_INTRO = `Anyone you tick below will be strangers again. ${START_OVER_INTRO.slice(START_OVER_INTRO.indexOf('They'))}`

/** The button that clears the pages: "Clear and start over with 2 people" once anyone is picked. */
export function clearLabel(picked: number): string {
  return picked ? `Clear and start over with ${count(picked)}` : 'Clear the pages'
}

const first = (name: string) => name.split(' ')[0]

/** "You're strangers again with Dana and Tom." By first name, as everywhere else; past three, the rest are counted. */
export function strangersText(people: { name: string }[]): string {
  const names = people.slice(0, people.length > 3 ? 2 : 3).map((person) => first(person.name))
  const rest = people.length - names.length
  if (rest) names.push(`${rest} others`)
  const listed = names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0]
  return `You're strangers again with ${listed}.`
}
