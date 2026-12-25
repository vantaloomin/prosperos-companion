import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import { Notice } from '../../components/Feedback'
import { RowNote, SwitchRow } from '../../components/Rows'

const KEY = ['debug-matches']

/** Settings > Data: every Matchlight like is liked back, to test matches and dates without swiping for them. */
export function DebugMatches() {
  const client = useQueryClient()
  const query = useQuery({ queryKey: KEY, queryFn: () => api<{ on: boolean }>('/debug-matches') })
  const [error, setError] = useState('')
  const change = async (on: boolean) => {
    setError('')
    try { client.setQueryData(KEY, await api<{ on: boolean }>('/debug-matches', { on }, 'PUT')) }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'That did not work.') }
  }
  return <>
    <span id="debug-matches-heading" className="visually-hidden">100% Matchlight matches</span>
    <SwitchRow label="100% Matchlight matches" checked={query.data?.on === true} disabled={!query.data} onChange={(checked) => void change(checked)}
      tip="Everyone you like on Matchlight likes you back. Passing still passes." />
    {error && <RowNote><Notice tone="error">{error}</Notice></RowNote>}
  </>
}
