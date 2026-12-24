/** Who the user is, as the forms hold it while it is edited, and what of it is new since it was last saved. */
import type { Persona, PersonaGender, World } from '../../types'
import { homeDraft, type HomeDraft } from './personaHomeText.ts'
import { petDrafts, petsBody, type PetDraft } from './personaPetsText.ts'
import { ageToSave } from './worldsText.ts'

/** `home` is where they live in the world they are in; a new persona has none yet. */
export interface PersonaDraft {
  name: string; gender: PersonaGender; age: string; about: string; looks: string; birthday: string; pets: PetDraft[]
  kind: string; lifespan: number | null; diet: string; avoids: string[] | null; home: HomeDraft | null
}

export function newDraft(): PersonaDraft {
  return { name: '', gender: '', age: '', about: '', looks: '', birthday: '', pets: [], kind: '', lifespan: null, diet: '', avoids: null, home: null }
}

export function draftOf(persona: Persona, world?: World): PersonaDraft {
  return { name: persona.name, gender: persona.gender, age: persona.age ? String(persona.age) : '', about: persona.about, looks: persona.looks ?? '', birthday: persona.birthday, pets: petDrafts(persona.pets),
    kind: persona.kind ?? '', lifespan: persona.lifespan ?? null, diet: persona.diet ?? '', avoids: persona.avoids ?? null, home: world ? homeDraft(world) : null }
}

/** The persona as the server takes it. An age that is not one yet, or a birthday without its day, is left out. */
export function personaBody(draft: PersonaDraft) {
  const { name, gender, about, looks, kind, lifespan, diet, avoids } = draft
  const age = ageToSave(draft.age)
  return { name, gender, about, looks, kind, lifespan, diet, avoids, pets: petsBody(draft.pets), ...(age === undefined ? {} : { age }), ...(draft.birthday.endsWith('-') ? {} : { birthday: draft.birthday }) }
}

type Body = ReturnType<typeof personaBody>

/** What differs from the last save, field by field; null when nothing does. */
export function changedBody(draft: PersonaDraft, saved: PersonaDraft): Partial<Body> | null {
  const before = personaBody(saved) as Record<string, unknown>
  const changed = Object.entries(personaBody(draft)).filter(([key, value]) => JSON.stringify(value) !== JSON.stringify(before[key]))
  return changed.length ? Object.fromEntries(changed) as Partial<Body> : null
}

export function homeMoved(draft: PersonaDraft, saved: PersonaDraft): boolean {
  return JSON.stringify(draft.home) !== JSON.stringify(saved.home)
}

/** A new persona needs the name the user gives it; everything else may stay blank. */
export function readyToMake(draft: PersonaDraft): boolean {
  const body = personaBody(draft)
  return !!draft.name.trim() && 'age' in body && 'birthday' in body
}
