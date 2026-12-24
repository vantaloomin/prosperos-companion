import type { Dating, DatingAim, DatingCard, DatingGender, DatingProfile } from '../../types'

export const DATING_STATUS_KEY = ['dating-status']
/** A profile while it is being filled in: age 0 and gender '' until the user says, never a guess. */
export type Draft = Omit<DatingProfile, 'gender'> & { gender: DatingGender | '' }
export const BLANK: Draft = { name: '', age: 0, gender: '', interested_in: ['woman', 'man', 'nonbinary'], looking_for: 'serious', age_min: 25, age_max: 40, bio: '' }

/** Each gender: its value, how the user says it of themself, and how they ask to be shown it. */
export const GENDERS: [DatingGender, string, string][] = [['woman', 'A woman', 'Women'], ['man', 'A man', 'Men'], ['nonbinary', 'Nonbinary', 'Nonbinary people']]
export const AIMS: [DatingAim, string][] = [['serious', 'A relationship'], ['casual', 'Something casual'], ['friends', 'New friends']]

/** What matching is for, on the store page and behind the title's "?". */
export function aboutMatches(words: Pick<Dating['words'], 'unseen'>): string {
  return `Someone you match with can become a companion. ${words.unseen}`
}

/** "Maya, 29" */
export function cardHeading(card: Pick<DatingCard, 'name' | 'age'>): string {
  return `${card.name}, ${card.age}`
}

/** "about 40 in human terms", beside the real age of someone of a long-lived kind; '' for everyone else. */
export function humanTerms(card: Pick<DatingCard, 'age' | 'life_age'>): string {
  return card.life_age && card.life_age !== card.age ? `about ${card.life_age} in human terms` : ''
}

/** The card as it is read out: "Aerwen, 225, about 40 in human terms". */
export function cardLabel(card: Pick<DatingCard, 'name' | 'age' | 'life_age'>): string {
  const terms = humanTerms(card)
  return terms ? `${cardHeading(card)}, ${terms}` : cardHeading(card)
}

/** "Showing women aged 25 to 40, looking for a relationship." */
export function interestText(profile: Pick<DatingProfile, 'interested_in' | 'looking_for' | 'age_min' | 'age_max'>): string {
  const who = GENDERS.filter(([value]) => profile.interested_in.includes(value)).map(([, , plural]) => plural.toLowerCase())
  const list = who.length > 1 ? `${who.slice(0, -1).join(', ')} and ${who[who.length - 1]}` : who[0]
  const aim = AIMS.find(([value]) => value === profile.looking_for)?.[1].toLowerCase() ?? ''
  const ages = profile.age_min === profile.age_max ? `${profile.age_min}` : `${profile.age_min} to ${profile.age_max}`
  return `Showing ${list} aged ${ages}, looking for ${aim}.`
}

/** The profile starts as who the user is in this world (Worlds > You here), so there is nothing to say twice. */
export function fromPersona(persona: Dating['persona']): Draft {
  if (!persona) return BLANK
  const gender = GENDERS.find(([value]) => value === persona.gender)?.[0] ?? ''
  const age = persona.age && persona.age >= 18 ? persona.age : 0
  return { ...BLANK, name: persona.name, age, gender, bio: persona.about.slice(0, 1000), interested_in: showFirst(gender), ...agesAround(age) }
}

/** Whether You here already says who the user is, so setting up skips that page. */
export const knowsYou = (draft: Draft): boolean => !!draft.name.trim() && draft.age >= 18 && draft.gender !== ''

/** Who is ticked under Show me until the user picks. */
export function showFirst(gender: DatingGender | ''): DatingGender[] {
  return gender === 'man' ? ['woman'] : gender === 'woman' ? ['man'] : BLANK.interested_in
}

/** The ages to start from: within ten years, as townsfolk look themselves (companion/world/dating.py `age_range`). */
export function agesAround(age: number): Pick<DatingProfile, 'age_min' | 'age_max'> {
  if (age < 18) return { age_min: BLANK.age_min, age_max: BLANK.age_max }
  return { age_min: Math.max(18, Math.round(age / 2 + 7), age - 10), age_max: Math.min(120, age + 10) }
}

/** The profile to save, or null while something it needs is missing. */
export function finished(draft: Draft): DatingProfile | null {
  if (draft.gender === '' || draft.age < 18 || draft.age_min < 18 || draft.age_min > draft.age_max || !draft.interested_in.length) return null
  return { ...draft, gender: draft.gender }
}
