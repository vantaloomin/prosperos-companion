import { useEffect, useRef, useState } from 'react'
import { api } from '../../api'
import type { Persona, World, Worlds } from '../../types'
import { changedBody, draftOf, homeMoved, type PersonaDraft } from './personaDraft'
import { homeDraft } from './personaHomeText'
import { settledPets } from './personaPetsText'

type Show = (draft: PersonaDraft, state: { saved: boolean; error: string | null }) => void

/** Saves the persona in use as it changes, one request at a time: only what is new since the last one, and what
 * changed while it ran goes in the next. What could not be saved goes again with the next change. */
class PersonaSaving {
  draft: PersonaDraft
  onSaved: (data: Worlds) => void = () => undefined
  private saved: PersonaDraft
  private running = false
  constructor(private persona: string, private world: string, start: PersonaDraft, private show: Show) {
    this.draft = this.saved = start
  }

  set(change: Partial<PersonaDraft>) {
    this.draft = { ...this.draft, ...change }
    this.show(this.draft, { saved: false, error: null })
  }

  async save() {
    if (this.running) return
    this.running = true
    try {
      while (await this.step()) this.show(this.draft, { saved: true, error: null })
    } catch (failure) {
      this.show(this.draft, { saved: false, error: failure instanceof Error ? failure.message : 'That was not saved.' })
    } finally { this.running = false }
  }

  private async step(): Promise<boolean> {
    const sent = this.draft
    const body = changedBody(sent, this.saved)
    if (body) {
      const data = await api<Worlds>(`/worlds/personas/${this.persona}`, body, 'PATCH')
      const pets = 'pets' in body ? data.persona.pets ?? [] : null
      if (pets) this.draft = { ...this.draft, pets: settledPets(this.draft.pets, sent.pets, pets) }
      // An age or birthday still being typed was left out, so it is not marked as saved.
      this.saved = { ...sent, age: 'age' in body ? sent.age : this.saved.age, birthday: 'birthday' in body ? sent.birthday : this.saved.birthday,
        pets: pets ? settledPets(sent.pets, sent.pets, pets) : this.saved.pets, home: this.saved.home }
      this.onSaved(data)
      return true
    }
    if (!homeMoved(sent, this.saved)) return false
    const data = await api<Worlds>(`/worlds/${this.world}/home`, sent.home, 'PUT')
    // A blank neighbourhood comes back as the one the app picked.
    const home = homeDraft(data.world)
    this.saved = { ...this.saved, home }
    if (this.draft.home === sent.home) this.draft = { ...this.draft, home }
    this.onSaved(data)
    return true
  }
}

/** The persona in use, saved as it changes: `set` follows the typing, `keep` saves (with a last change, for a pick). */
export function usePersonaSaving(persona: Persona, world: World, onSaved: (data: Worlds) => void) {
  const [shown, setShown] = useState<{ draft: PersonaDraft; saved: boolean; error: string | null }>(() => ({ draft: draftOf(persona, world), saved: false, error: null }))
  const saving = useRef<PersonaSaving | null>(null)
  const current = () => saving.current ??= new PersonaSaving(persona.id, world.id, shown.draft, (draft, state) => setShown({ draft, ...state }))
  useEffect(() => { if (saving.current) saving.current.onSaved = onSaved })
  // Words still in a box when the page closes or the phone goes to another app are kept too.
  useEffect(() => {
    const keep = () => { void saving.current?.save() }
    document.addEventListener('visibilitychange', keep)
    return () => { document.removeEventListener('visibilitychange', keep); keep() }
  }, [])
  const set = (change: Partial<PersonaDraft>) => current().set(change)
  const keep = (change?: Partial<PersonaDraft>) => {
    current().onSaved = onSaved
    if (change) set(change)
    void current().save()
  }
  return { ...shown, set, keep }
}
