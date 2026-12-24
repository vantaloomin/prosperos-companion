import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { FolderInput, FolderOpen } from 'lucide-react'
import { api } from '../../api'
import type { DataFolderStatus } from '../../types'
import { Notice } from '../../components/Feedback'
import { ActionRow, TitledRows } from '../../components/Rows'
import { SectionPending } from '../../components/SectionPending'
import { shownPath } from '../../paths'

const DATA_FOLDER_KEY = ['data-folder']

// Where the workspace lives, and moving it into the app's own folder (companion/data_folder.py).
export function DataFolder() {
  const client = useQueryClient()
  const status = useQuery({ queryKey: DATA_FOLDER_KEY, queryFn: () => api<DataFolderStatus>('/backups/data-folder') })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)
  // Busy controls are marked, not disabled: disabling the focused control would drop keyboard focus.
  const run = async (action: () => Promise<unknown>, fallback: string) => {
    if (busy) return
    setBusy(true)
    setError(null)
    try { await action() } catch (failure) {
      setError(failure instanceof Error ? failure.message : fallback)
    } finally { setBusy(false) }
  }
  const open = () => run(() => api('/backups/data-folder/open', {}), 'The folder could not be opened.')
  const move = () => run(async () => {
    client.setQueryData(DATA_FOLDER_KEY, await api<DataFolderStatus>('/backups/data-folder/move', {}))
    setConfirming(false)
  }, 'The move could not be set up.')
  const cancel = () => run(async () => {
    client.setQueryData(DATA_FOLDER_KEY, await api<DataFolderStatus>('/backups/data-folder/move', undefined, 'DELETE'))
  }, 'The move was not cancelled.')
  const data = status.data
  if (!data) return <SectionPending queries={[status]} heading="data-folder-heading" title="Data folder" />
  return (
    <TitledRows id="data-folder-heading" title="Data folder" tip="Everything the Companion keeps is in this folder: your conversations, memories, life, images, logs and backups."
      after={<>
        {error && <Notice tone="error">{error}</Notice>}
        {data.notes.map((note) => <Notice key={note}>{note}</Notice>)}
        {data.pending && (
          <Notice action={<button type="button" className="text-button" aria-disabled={busy} onClick={() => void cancel()}>Cancel</button>}>
            Your data will move to {shownPath(data.target)} the next time the Companion starts. Close it and start it again to finish.
          </Notice>
        )}
      </>}>
      <ActionRow label="Where it is" sub={shownPath(data.path)}
        tip={data.portable ? 'Your data is inside the app folder, so it goes wherever the app folder goes. Copy or move the whole app folder together, and keep its Data folder with it.' : undefined}>
        <button type="button" className="text-button" aria-disabled={busy} onClick={() => void open()}><FolderOpen aria-hidden="true" />Open</button>
      </ActionRow>
      {!data.portable && !data.pending && (
        <ActionRow label="Keep it in the app folder" sub={data.reason || shownPath(data.target)}
          tip="Keeps everything together, for example on an external drive. The Companion copies your data when it next starts, checks the copy, and leaves the old folder as it was until you delete it.">
          {!data.reason && (confirming
            ? <span className="row-actions">
                <button type="button" className="text-button" aria-disabled={busy} onClick={() => void move()}>Move on next start</button>
                <button type="button" className="text-button" onClick={() => setConfirming(false)}>Keep it here</button>
              </span>
            : <button type="button" className="text-button" onClick={() => setConfirming(true)}><FolderInput aria-hidden="true" />Move…</button>)}
        </ActionRow>
      )}
    </TitledRows>
  )
}
