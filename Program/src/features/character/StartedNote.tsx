import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import type { Message } from '../../types'
import { refocus } from './refocus'
import { takeStarted } from './started'

/** "Yasuo is now one of your companions. Undo", the app's own line where a chat that was just started begins (Iris).
 * Undo takes them out of the companions again and opens the chat that was open before. For a companion who turned out to
 * be someone already met, it says that instead, and Undo makes them two people again. */
export function StartedNote({ companionId, messages }: { companionId: string; messages: Pick<Message, 'role'>[] }) {
  const client = useQueryClient()
  const [who] = useState(() => takeStarted(companionId))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // Once they have been written to it can no longer be undone.
  if (!who || !who.joined && messages.some((message) => message.role === 'user')) return null
  const undo = async () => {
    setBusy(true)
    try {
      await api(who.joined ? '/companion/cast/part' : '/companion/cast/undo', { companion_id: who.id })
      await refocus(client)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That could not be undone.')
      setBusy(false)
    }
  }
  return <p className="group-note look-note" role="note">
    {error || <>{who.joined ? `${who.name} is the same person you met before.` : `${who.name} is now one of your companions.`} <button type="button" className="text-button inline" disabled={busy} onClick={() => void undo()}>{busy ? 'Undoing…' : 'Undo'}</button></>}
  </p>
}
