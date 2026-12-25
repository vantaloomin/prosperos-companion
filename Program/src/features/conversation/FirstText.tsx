import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import { HISTORY_KEY } from '../../companion'
import type { Companion, FirstWord, TextCheck } from '../../types'
import { givenName } from '../character/castText.ts'
import { CHATS_KEY } from '../chats/useChats'
import { firstText } from './firstText'

/** Before the first message: whose it is, as the app decided from how you know each other, and one tap to change it. */
export function FirstText({ companion }: { companion: Companion }) {
  const client = useQueryClient()
  const key = ['first-word', companion.id]
  const found = useQuery({ queryKey: key, queryFn: () => api<FirstWord>(`/companion/first-word?companion_id=${encodeURIComponent(companion.id)}`) })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!found.data) return null
  const { line, swap, to } = firstText(found.data, givenName(companion.version.name))
  const change = async () => {
    setBusy(true)
    setError('')
    try {
      client.setQueryData(key, await api<FirstWord>('/companion/first-word', { companion_id: companion.id, who: to }, 'PUT'))
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not work. Please try again.')
      return
    } finally { setBusy(false) }
    if (to === 'you') return
    try {
      // Asked right away, so they don't wait for the next minute's check (useTexts.ts).
      const sent = await api<TextCheck>(`/life/texts/check?companion_id=${encodeURIComponent(companion.id)}`, {})
      if (!sent.message) return
      void client.invalidateQueries({ queryKey: CHATS_KEY })
      void client.invalidateQueries({ queryKey: HISTORY_KEY })
    } catch { /* The next check tries again. */ }
  }
  return <p className="start-first" role="status">{error || line} <button type="button" className="text-button inline" disabled={busy} onClick={() => void change()}>{swap}</button></p>
}
