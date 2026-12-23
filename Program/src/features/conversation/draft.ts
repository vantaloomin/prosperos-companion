/**
 * The unsent message survives reloads and failed sends. Its client id is tied to the exact text, so
 * retrying an unchanged message can never duplicate it, while an edited message is a new message.
 */
import { newId } from '../../ids.ts'

export interface DraftPicture { id: string; width: number; height: number }
export interface Draft { text: string; clientId: string; pictures?: DraftPicture[] }

export const DRAFT_KEY = 'companion:draft'

export function newDraft(text = '', makeId: () => string = newId, pictures: DraftPicture[] = []): Draft {
  return { text, clientId: makeId(), pictures }
}

export function editDraft(draft: Draft, text: string, makeId?: () => string): Draft {
  return text === draft.text ? draft : newDraft(text, makeId, draft.pictures)
}

/** Adding or removing a picture makes a different message, so it gets a new client id too. */
export function pictureDraft(draft: Draft, pictures: DraftPicture[], makeId?: () => string): Draft {
  return newDraft(draft.text, makeId, pictures)
}

/** `key` keeps another chat's draft apart (a group chat's, src/features/groups). */
export function readDraft(storage: Pick<Storage, 'getItem'> | undefined, key = DRAFT_KEY): Draft {
  try {
    const value = JSON.parse(storage?.getItem(key) ?? 'null')
    if (value && typeof value.text === 'string' && typeof value.clientId === 'string') return value
  } catch { /* A damaged draft slot starts empty. */ }
  return newDraft()
}

export function writeDraft(storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined, draft: Draft, key = DRAFT_KEY) {
  try {
    if (draft.text || draft.pictures?.length) storage?.setItem(key, JSON.stringify(draft))
    else storage?.removeItem(key)
  } catch { /* Storage can be unavailable; the composer still holds the text. */ }
}

/** Puts a line in the companion's composer, after anything already typed there; it is never sent on its own. Open their
 * chat next, then `focusComposer`. */
export function draftLine(storage: Storage | undefined, line: string) {
  const draft = readDraft(storage, DRAFT_KEY)
  writeDraft(storage, draft.text.trim() ? { ...draft, text: `${draft.text.trimEnd()} ${line}` } : newDraft(line, undefined, draft.pictures), DRAFT_KEY)
}

/** Asking them to come to where the user is: home, or out where their story is; for after work while they are on a shift.
 * The app reads it by its own rules (companion/life/joining.py, coming_over.py), so the user can reword it. */
export function joinLine(place: string, home: boolean, working: boolean): string {
  const after = working ? " when you're done with work" : ''
  return home ? `Want to come over to my place${after}?` : `I'm at ${place}. Want to come join me${after}?`
}
