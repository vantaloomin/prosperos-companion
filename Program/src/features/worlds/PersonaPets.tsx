import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Plus, X } from 'lucide-react'
import { api } from '../../api'
import type { Persona, PetsView } from '../../types'
import { MAX_PET_AGE, PET_KINDS, PETS_KEY, ageChoice } from '../pets/petText'
import { Stepper } from '../../components/NumberFields'
import { InfoTip } from '../../components/InfoTip'
import { MAX_PETS, newPet, petName, putBack, unsetAge, type PetDraft } from './personaPetsText'

/** The user's own pets: only what the user writes, never invented. Once saved they live their lives in the world,
 * and how each is today shows here in plain words. `onChange` follows the typing; `onDone` is a change to keep: a pick,
 * a pet removed, or a box left. */
export function PersonaPets({ drafts, onChange, onDone, persona }: { drafts: PetDraft[]; onChange: (drafts: PetDraft[]) => void; onDone: (drafts: PetDraft[]) => void; persona?: Persona }) {
  const [removed, setRemoved] = useState<{ pet: PetDraft; at: number } | null>(null)
  const lives = useQuery({ queryKey: PETS_KEY, queryFn: () => api<PetsView>('/life/pets'), enabled: !!persona?.active, retry: false })
  const status = (name: string) => lives.data?.yours.find((pet) => pet.name.toLowerCase() === name.trim().toLowerCase())?.status
  const changed = (index: number, change: Partial<PetDraft>) => drafts.map((pet, at) => at === index ? { ...pet, ...change } : pet)
  const set = (index: number, change: Partial<PetDraft>) => onChange(changed(index, change))
  const pick = (index: number, change: Partial<PetDraft>) => onDone(changed(index, change))
  const remove = (index: number) => {
    setRemoved(petName(drafts[index]) ? { pet: drafts[index], at: index } : null)
    onDone(drafts.filter((_, at) => at !== index))
  }
  const undo = () => {
    if (removed) onDone([...drafts.slice(0, removed.at), putBack(removed.pet), ...drafts.slice(removed.at)])
    setRemoved(null)
  }
  return (
    <fieldset className="persona-pets">
      <legend><span className="label-row">Your pets<InfoTip id="persona-pets-about" label="Your pets" text="Pets you add here have lives of their own: off days, vet visits, growing old. Your companions know them by name. Leave the age and the app picks one that fits their looks." /></span></legend>
      {drafts.map((pet, index) => (
        <div className="persona-pet" key={pet.row}>
          <div className="persona-pet-row">
            <div className="field">
              <label htmlFor={`persona-pet-name-${index}`}>Name</label>
              <input autoComplete="off" id={`persona-pet-name-${index}`} value={pet.name} maxLength={40} placeholder="Biscuit" onChange={(event) => set(index, { name: event.target.value })} onBlur={() => pick(index, { name: petName(pet) })} />
            </div>
            <div className="field">
              <label htmlFor={`persona-pet-kind-${index}`}>Kind</label>
              <select id={`persona-pet-kind-${index}`} value={pet.kind} onChange={(event) => pick(index, { kind: event.target.value })}>
                {PET_KINDS.map((kind) => <option key={kind.id} value={kind.id}>{kind.label}</option>)}
              </select>
            </div>
            <Stepper label="Age" value={pet.age} min={-1} max={MAX_PET_AGE} onChange={(age) => pick(index, { age })} format={(years) => ageChoice(years, unsetAge(pet))} />
          </div>
          <label htmlFor={`persona-pet-looks-${index}`}>Looks</label>
          <input autoComplete="off" id={`persona-pet-looks-${index}`} value={pet.looks} maxLength={160} placeholder="a one-eyed orange tabby" onChange={(event) => set(index, { looks: event.target.value })} onBlur={() => onDone(drafts)} />
          {status(pet.name) && <p className="subtle pet-status">{status(pet.name)}</p>}
          <button type="button" className="text-button" onClick={() => remove(index)}><X aria-hidden="true" />Remove {pet.name.trim() || 'this pet'}</button>
        </div>
      ))}
      {removed && drafts.length < MAX_PETS && <p className="subtle pet-removed" role="status">Removed {petName(removed.pet)}. <button type="button" className="text-button inline" onClick={undo}>Undo</button></p>}
      {drafts.length < MAX_PETS && (
        <button type="button" className="button quiet" onClick={() => { setRemoved(null); onChange([...drafts, newPet()]) }}><Plus aria-hidden="true" />Add a pet</button>
      )}
    </fieldset>
  )
}
