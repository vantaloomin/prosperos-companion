import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Trash2 } from 'lucide-react'
import { api } from '../../api'
import type { ModelCallLog } from '../../types'
import { Notice } from '../../components/Feedback'
import { ActionRow, RowNote, SwitchRow } from '../../components/Rows'

const KEY = ['model-calls']

function size(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function times(count: number): string {
  return count === 1 ? 'once' : `${count} times`
}

/** How often a reply could ask to look further back in memory since the app started, and how often it did
 * (companion/memory/look_back.py). */
function lookBackText({ offered, asked }: { offered: number; asked: number }): string {
  if (!offered) return 'Looking further back, since the app started: not offered yet.'
  return `Looking further back, since the app started: offered ${times(offered)}, ${asked ? `used ${times(asked)}` : 'not used yet'}.`
}

/** Settings > Data: write every model request and response down in full, to find out why a reply came out
 * strange (companion/model_calls.py). Off by default; the files hold the chats word for word. PC only. */
export function ModelCalls() {
  const client = useQueryClient()
  const log = useQuery({ queryKey: KEY, queryFn: () => api<ModelCallLog>('/model-calls') })
  const [error, setError] = useState('')
  const change = async (body?: { recording: boolean }) => {
    setError('')
    try { client.setQueryData(KEY, await api<ModelCallLog>('/model-calls', body ?? {}, body ? 'PUT' : 'DELETE')) }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'That did not work.') }
  }
  const data = log.data
  return <>
    <span id="model-calls-heading" className="visually-hidden">Record model calls</span>
    <SwitchRow label="Record model calls" checked={data?.recording === true} disabled={!data} onChange={(checked) => void change({ recording: checked })}
      tip="For tracking down a strange reply: every request the app sends to your model, in full, and exactly what came back, one file a day in the logs folder, kept 7 days. Keys are never written. The files hold your chats and your companions' prompts word for word, so only share them with someone you trust." />
    {data && data.files > 0 && <ActionRow label="Recorded calls" sub={size(data.bytes)}>
      <span className="row-actions">
        <a className="text-button" href="/api/model-calls/download" download><Download aria-hidden="true" />Save for support</a>
        <button type="button" className="text-button" aria-label="Delete recorded calls" onClick={() => void change()}><Trash2 aria-hidden="true" />Delete</button>
      </span>
    </ActionRow>}
    {data?.recording && data.look_back && <RowNote>{lookBackText(data.look_back)}</RowNote>}
    {error && <RowNote><Notice tone="error">{error}</Notice></RowNote>}
  </>
}
