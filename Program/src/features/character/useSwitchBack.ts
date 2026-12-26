import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import type { View } from '../../companion'
import type { CastDraft, Companion, SameAs } from '../../types'
import { refocus } from './refocus'
import { started } from './started'

/** Open another companion's chat, or another page of theirs (`view`). The main companion stays the main one. */
export function useSwitchBack(go: (view: View) => void) {
  const client = useQueryClient()
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const switchTo = async (companionId: string, view: View = 'conversation') => {
    setBusy(companionId)
    setError('')
    try {
      await api<Companion>('/companion/cast/focus', { companion_id: companionId })
      // Every view showed the other companion's life; start them all from the one now in focus.
      await refocus(client)
      go(view)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not open.')
    } finally { setBusy(null) }
  }
  return { switchTo, busy, error }
}

/** Make a townsperson or a match a companion from the profile the town gives them, then open their chat ("the world exists outside of User"): the Character page changes anything afterwards. */
export function useStartWith(go: (view: View) => void) {
  const client = useQueryClient()
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const startWith = async (key: string) => {
    setBusy(key)
    setError('')
    try {
      const draft = await api<CastDraft>(`/companion/cast/draft?key=${encodeURIComponent(key)}`)
      const companion = await api<Companion>('/companion/cast/switch', { key, definition: draft.definition, ties: [] })
      if (draft.main) started({ id: companion.id, name: draft.person.name })
      await refocus(client, companion)
      go('conversation')
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'They could not become a companion. Try again.')
    } finally { setBusy(null) }
  }
  return { startWith, busy, error }
}

/** Someone met and a companion made apart from them are one person (companion/same_person.py): nothing either has is lost,
 * and the companion's chat opens with a line that takes it back. */
export function useJoin(go: (view: View) => void) {
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const join = async (key: string, companion: SameAs, name: string) => {
    setBusy(true)
    setError('')
    try {
      const joined = await api<Companion>('/companion/cast/join', { key, companion_id: companion.id })
      started({ id: joined.id, name, joined: true })
      await refocus(client, joined)
      go('conversation')
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'They could not be joined. Try again.')
    } finally { setBusy(false) }
  }
  return { join, busy, error }
}
