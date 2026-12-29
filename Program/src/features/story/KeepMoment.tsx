import { useRef, useState } from 'react'
import { useQueryClient, type QueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import { MEMORIES_KEY } from '../../companion'
import type { Memory } from '../../types'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Notice } from '../../components/Feedback'
import { TextArea } from '../../components/Fields'
import { CLOSENESS_KEY } from '../memories/closenessText'
import { happenedAt, titleFrom } from '../memories/memoryGroups'
import { PREVIEW_KEY } from '../memories/receiptRows'
import { keptText, type MomentRequest } from './storyText'

export const KEEP_MOMENT = 'Keep as a shared moment'

/** A moment just kept: who will remember it, and the memories it made, for Undo. */
export interface Kept { names: string[]; memories: string[] }

function changed(client: QueryClient) {
  for (const queryKey of [MEMORIES_KEY, CLOSENESS_KEY, PREVIEW_KEY]) void client.invalidateQueries({ queryKey })
}

/** Under the story once a moment is kept: a quiet line that says who will remember it, and Undo (Iris). */
export function KeptLine({ kept, onUndone }: { kept: Kept; onUndone: () => void }) {
  const client = useQueryClient()
  const left = useRef([...kept.memories])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const undo = async () => {
    setBusy(true)
    setError('')
    try {
      while (left.current.length) {
        await api(`/memories/${left.current[0]}/delete`, { delete_sources: false })
        left.current.shift()
      }
      changed(client)
      onUndone()
    } catch (failure) {
      changed(client)
      setError(failure instanceof Error ? failure.message : 'That did not work. Try again.')
      setBusy(false)
    }
  }
  return (
    <div className="story-notice">
      <p className="subtle story-kept">{keptText(kept.names)}{kept.memories.length > 0 && <> <button type="button" className="text-button inline" disabled={busy} onClick={() => void undo()}>Undo</button></>}</p>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  )
}

/** A reply of the Story kept as a shared moment, without leaving the Story: its words, for the user to put their own
 * way, and whose moment it is, picked already (storyText.ts `momentRequest`). Each one gets it in their Memories. */
export function KeepMoment({ request, onClose, onKept }: { request: MomentRequest; onClose: () => void; onKept: (kept: Kept) => void }) {
  const client = useQueryClient()
  const [text, setText] = useState(request.text.slice(0, 4000))
  const [picked, setPicked] = useState(request.picked)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  // The memories made so far: one that failed partway is saved again, and Undo takes back all of it.
  const made = useRef<string[]>([])
  const theirs = request.there.filter((companion) => picked.includes(companion.id))
  const toggle = (id: string) => setPicked((now) => (now.includes(id) ? now.filter((item) => item !== id) : [...now, id]))
  const save = async () => {
    setSaving(true)
    setError('')
    const value = text.trim()
    try {
      // Saved again after one failed, a moment someone has already stays the one they have (memory/records.py).
      for (const companion of theirs) {
        const memory = await api<Memory & { created: boolean }>('/memories', { layer: 'shared_experience', subject: titleFrom(value), value, applies_from: request.on ? happenedAt(request.on) : null, companion_id: companion.id })
        if (memory.created) made.current.push(memory.id)
      }
      changed(client)
      onKept({ names: theirs.map((companion) => companion.name), memories: made.current })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That moment was not saved.')
      setSaving(false)
    }
  }
  const only = request.there.length === 1 ? request.there[0].name : null
  return (
    <ConfirmDialog wide title={only ? `${KEEP_MOMENT} with ${only}` : KEEP_MOMENT} onClose={onClose} actions={<>
      <button type="button" className="button" onClick={onClose}>Cancel</button>
      <button type="button" className="button primary" disabled={saving || !text.trim() || !theirs.length} onClick={() => void save()}>Keep</button>
    </>}>
      {!only && (
        <fieldset className="moment-with">
          <legend>Who remembers it</legend>
          {request.there.map((companion) => (
            <label key={companion.id} className="checkbox-row">
              <input type="checkbox" checked={picked.includes(companion.id)} onChange={() => toggle(companion.id)} />
              <span>{companion.name}</span>
            </label>))}
        </fieldset>
      )}
      <TextArea label="What to remember" value={text} onChange={setText} rows={8} maxLength={4000} tip="Write it the way it should be remembered." />
      {error && <Notice tone="error">{error}</Notice>}
    </ConfirmDialog>
  )
}
