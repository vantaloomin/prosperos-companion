import type { PersonaPet } from '../../types'
import { appDate } from '../../appTime.ts'

/** One of the user's pets being edited; `age` -1 keeps the age it has (or, for a new one, lets the app pick). `was` is
 * the name it is saved under, so a new name is still the same pet; `row` tells the rows on screen apart. */
export type PetDraft = { name: string; kind: string; looks: string; age: number; born?: string; was?: string; row: number }

export const MAX_PETS = 8

let rows = 0
const nextRow = () => ++rows

export const newPet = (): PetDraft => ({ row: nextRow(), name: '', kind: 'cat', looks: '', age: -1 })

export function petDrafts(pets?: PersonaPet[]): PetDraft[] {
  return (pets ?? []).map((pet) => ({ row: nextRow(), name: pet.name, kind: pet.kind, looks: pet.looks, age: -1, born: pet.born, was: pet.name }))
}

/** A pet's name as saved: a saved pet whose name was cleared keeps the one it had, and only Remove takes it away. */
export const petName = (pet: PetDraft) => pet.name.trim() || pet.was || ''

/** The pets as saved: rows never named dropped; an age only when the user set one (else the pet keeps its birth
 * date). */
export function petsBody(drafts: PetDraft[]): { name: string; kind: string; looks: string; age: number | null; was?: string }[] {
  return drafts.filter(petName).map((pet) => ({
    name: petName(pet), kind: pet.kind, looks: pet.looks.trim(), age: pet.age < 0 ? null : pet.age,
    ...(pet.was && pet.was !== petName(pet) ? { was: pet.was } : {}),
  }))
}

/** The drafts once `saved` came back: each knows the name and birth date it now has, whatever was typed meanwhile. */
export function settledPets(drafts: PetDraft[], sent: PetDraft[], saved: PersonaPet[]): PetDraft[] {
  const kept = sent.filter(petName)
  return drafts.map((pet) => {
    const at = kept.findIndex((item) => item.row === pet.row)
    return at < 0 || !saved[at] ? pet : { ...pet, was: saved[at].name, born: saved[at].born }
  })
}

/** A pet put back after Remove: a new one to the app, with the age it had. */
export function putBack(pet: PetDraft, today = appDate()): PetDraft {
  return { ...pet, was: undefined, age: pet.age < 0 && pet.born ? Math.max(0, yearsSince(pet.born, today)) : pet.age }
}

const yearsSince = (born: string, today: Date) => Math.floor((today.getTime() - new Date(`${born}T12:00:00`).getTime()) / (365.25 * 86400000))

/** What leaving the age alone means: the age a saved pet has now, or one picked to fit a new pet's looks. */
export function unsetAge(pet: PetDraft, today = appDate()): string {
  if (!pet.born) return 'Picked for you'
  const years = yearsSince(pet.born, today)
  return years < 1 ? 'Under a year' : `${years} year${years === 1 ? '' : 's'} old`
}
