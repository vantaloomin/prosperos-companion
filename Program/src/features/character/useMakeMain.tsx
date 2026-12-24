import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import type { CastMember } from '../../types'
import { Notice } from '../../components/Feedback'
import { CAST_KEY } from '../groups/groupState'
import { givenName } from './castText'
import { mainOf } from './mainText'

/** Makes someone the main companion, at once and with an Undo. Only this ever changes who it is. */
export function useMakeMain(members: CastMember[]) {
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState<{ name: string; before: string | null } | null>(null)
  const put = async (id: string) => {
    setBusy(true)
    setError('')
    try {
      client.setQueryData(CAST_KEY, await api<{ members: CastMember[] }>('/companion/cast/main', { companion_id: id }))
      // Everywhere else that says who is the main one.
      for (const key of ['chats', 'web', 'groups', 'group', 'notifications']) void client.invalidateQueries({ queryKey: [key] })
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not work. Try again.')
      return false
    } finally { setBusy(false) }
  }
  const make = async (member: CastMember) => {
    const before = mainOf(members)?.id ?? null
    if (await put(member.id)) setDone({ name: givenName(member.name), before })
  }
  const undo = async () => { if (done?.before && await put(done.before)) setDone(null) }
  const said = <div aria-live="polite">
    {error ? <Notice tone="error">{error}</Notice>
      : done && <p className="subtle">{done.name} is now your main companion.{done.before && <> <button type="button" className="text-button inline" disabled={busy} onClick={() => void undo()}>Undo</button></>}</p>}
  </div>
  return { make, busy, said }
}
