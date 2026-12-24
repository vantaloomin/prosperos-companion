/** The quick start and per-field rewrites, drafted by the configured text model (docs/character-drafting.md). */
import type { CharacterDefinition, CitySummary, Relationship } from '../../types'
import { emptyDefinition, joinItems, type ListTexts } from './definition.ts'
import type { RoutineBlock } from './schedule.ts'

export interface DraftRequest { idea: string; name: string; relationship: Relationship; age: string; pronouns: NonNullable<CharacterDefinition['pronouns']>; vibe: string; home_city: string; timezone: string; emotional_edges: boolean
  /** Kept for the drafted sheet; the model drafts the same either way. */
  starting_closeness: number }
export interface DraftResult { definition: CharacterDefinition; career: { id: string; name: string } | null; prompt_version: string }

export type DraftField = 'identity' | 'personality' | 'voice' | 'skills' | 'flaws' | 'interests' | 'background' | 'appearance' | 'routine' | 'life_themes' | 'schedule'
export type FieldValue = string | string[] | RoutineBlock[]
export interface FieldResult { field: DraftField; value: FieldValue }

/** What the form holds: the definition and the list fields it edits as text. */
export interface FormState { definition: CharacterDefinition; texts: ListTexts }

export const AGES = [
  { value: '', label: 'Any adult age' }, { value: 'twenties', label: '20s' }, { value: 'thirties', label: '30s' },
  { value: 'forties', label: '40s' }, { value: 'fifties', label: '50s' }, { value: 'sixty or older', label: '60 or older' },
]

export const VIBES = ['Dry humour', 'Warm and chatty', 'Quiet homebody', 'Outdoorsy', 'Blunt', 'Overthinker', 'Nerdy', 'Easygoing', 'Ambitious', 'Chaotic']

export function emptyRequest(timezone: string): DraftRequest {
  return { idea: '', name: '', relationship: 'friendship', age: '', pronouns: '', vibe: '', home_city: '', timezone, emotional_edges: false, starting_closeness: 1 }
}

/** The picks so far as an empty form to fill in by hand, so nothing already chosen is asked for again. */
export function formFromPicks(request: DraftRequest, city?: Pick<CitySummary, 'id' | 'name' | 'region'>): CharacterDefinition {
  const idea = request.idea.trim()
  const age = AGES.find((item) => item.value && item.value === request.age)
  const identity = idea && age ? `${/[.!?]$/.test(idea) ? idea : `${idea}.`} In their ${age.value === 'sixty or older' ? 'sixties or older' : age.value}.` : idea
  return { ...emptyDefinition(request.timezone), name: request.name.trim(), relationship: request.relationship, starting_closeness: request.starting_closeness,
    pronouns: request.pronouns, home_city: city?.id ?? '', location: city ? [city.name, city.region].filter(Boolean).join(', ') : '', identity, personality: request.vibe.trim() }
}

export function vibeList(vibe: string): string[] {
  return vibe.split(',').map((item) => item.trim()).filter(Boolean)
}

/** A vibe chip adds or removes itself from the free-text vibe, keeping whatever else the user typed. */
export function toggleVibe(vibe: string, pick: string): string {
  const items = vibeList(vibe)
  const has = items.some((item) => item.toLowerCase() === pick.toLowerCase())
  return (has ? items.filter((item) => item.toLowerCase() !== pick.toLowerCase()) : [...items, pick]).join(', ')
}

const LIST_TEXT: Partial<Record<DraftField, { key: keyof ListTexts; join: (items: string[]) => string }>> = {
  skills: { key: 'skills', join: (items) => items.join('\n') }, flaws: { key: 'flaws', join: (items) => items.join('\n') },
  interests: { key: 'interests', join: joinItems }, life_themes: { key: 'themes', join: joinItems },
}

/** The field as the form shows it, so a rewrite can be undone exactly. */
export function fieldValue(state: FormState, field: DraftField): FieldValue {
  const list = LIST_TEXT[field]
  if (list) return state.texts[list.key]
  return state.definition[field]
}

export function withField(state: FormState, field: DraftField, value: FieldValue): FormState {
  const list = LIST_TEXT[field]
  if (list) return { ...state, texts: { ...state.texts, [list.key]: Array.isArray(value) ? list.join(value as string[]) : value } }
  return { ...state, definition: { ...state.definition, [field]: value } }
}

/** What happened and what to do, with the service's own words when it gave them (companion/providers/chat.py). */
export function turnedDown(text: string): string {
  if (!/turned down the request/.test(text)) return text
  const said = /It said: "(.*)"$/s.exec(text)?.[1]
  return `Your text model turned down the request, so nothing was written yet.${said ? ` The service said: "${said}"` : ''} Pick another model in Settings, or fill in the form yourself.`
}

/** Pronouns the user can choose; left alone, the app picks them or reads them from the description. */
export const PRONOUNS = [{ value: 'she/her', label: 'She/her' }, { value: 'he/him', label: 'He/him' }, { value: 'they/them', label: 'They/them' }] as const

/** Whether the text model runs on this computer or the home network, where a long wait is ordinary. */
export function runsHere(address: string): boolean {
  try {
    const host = new URL(address).hostname
    return host === 'localhost' || host === '[::1]' || host.endsWith('.local') || /^(127|10|192\.168|172\.(1[6-9]|2\d|3[01]))\./.test(host)
  } catch { return false }
}

/** "12 s" or "1 min 5 s": how long a draft has been going. */
export function waited(seconds: number): string {
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`
}
