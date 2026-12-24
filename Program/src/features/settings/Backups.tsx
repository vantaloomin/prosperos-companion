import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Archive, RotateCcw } from 'lucide-react'
import { api } from '../../api'
import { useWorkspaceSettings } from '../../companion'
import type { AutoBackups, BackupList, BackupResult } from '../../types'
import { Notice } from '../../components/Feedback'
import { ActionRow, FoldRow, RowNote, SettingRow, SwitchRow, TitledRows } from '../../components/Rows'
import { SectionPending } from '../../components/SectionPending'
import { backupDetails, backupTitle } from './backupText'
import { shownPath } from '../../paths'

const BACKUPS_KEY = ['backups']
const formatDate = (iso: string) => new Date(iso).toLocaleString()

export function Backups() {
  const client = useQueryClient()
  const list = useQuery({ queryKey: BACKUPS_KEY, queryFn: () => api<BackupList>('/backups') })
  const [result, setResult] = useState<{ tone: 'info' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [datasets, setDatasets] = useState(false)
  const [confirming, setConfirming] = useState<string | null>(null)
  const loraMaker = useWorkspaceSettings().data?.lora_maker
  // Busy controls are marked, not disabled: disabling the focused control would drop keyboard focus.
  const run = async (action: () => Promise<unknown>, fallback: string) => {
    if (busy) return
    setBusy(true)
    try { await action() } catch (error) {
      setResult({ tone: 'error', text: error instanceof Error ? error.message : fallback })
    } finally { setBusy(false) }
  }
  const backup = () => run(async () => {
    const created = await api<BackupResult>(`/backups?include_datasets=${datasets}`, {})
    setResult({ tone: 'info', text: `Backup saved to ${shownPath(created.path)}.` })
    await client.invalidateQueries({ queryKey: BACKUPS_KEY })
  }, 'The backup failed.')
  const choose = (name: string) => run(async () => {
    client.setQueryData(BACKUPS_KEY, await api<BackupList>(`/backups/${encodeURIComponent(name)}/restore`, {}))
    setConfirming(null)
    setResult(null)
  }, 'That backup cannot be restored.')
  const cancel = () => run(async () => {
    client.setQueryData(BACKUPS_KEY, await api<BackupList>('/backups/restore', undefined, 'DELETE'))
  }, 'The restore was not cancelled.')
  const pending = list.data?.pending
  if (!list.data) return <SectionPending queries={[list]} heading="backup-heading" title="Backups" />
  const backups = list.data.backups
  return (
    <TitledRows id="backup-heading" title="Backups"
      tip={`A copy of the world you are in, saved beside it: your conversation, memories, life${loraMaker ? ', images and adapters' : ' and images'}. Your API keys are not included. Anything you delete later stays in backups made before.`}
      after={<>
        {result && <Notice tone={result.tone}>{result.text}</Notice>}
        {pending && (
          <Notice action={<button type="button" className="text-button" aria-disabled={busy} onClick={() => void cancel()}>Cancel</button>}>
            {pending.name} will be restored the next time the Companion starts. Close it and start it again to finish.
          </Notice>
        )}
      </>}>
      <AutoBackupsSetting list={list.data} onSaved={() => void client.invalidateQueries({ queryKey: BACKUPS_KEY })} />
      <ActionRow label="Back up this world"><button type="button" className="text-button" aria-disabled={busy} onClick={() => void backup()}><Archive aria-hidden="true" />{busy ? 'Working…' : 'Back up now'}</button></ActionRow>
      <SwitchRow nested label="Include reference pictures" checked={datasets} onChange={setDatasets}
        tip={loraMaker ? 'The pictures you collected to train a character adapter. The adapters themselves are always included.' : 'The profile pictures you kept for your companion.'} />
      {backups.length > 0 && <FoldRow summary="Restore a backup" value={backups.length}>
        <RowNote>Restoring replaces this workspace when the Companion next starts. The current one is moved aside, not deleted, and anything you deleted since the backup stays deleted. Your current settings, connections and paired phones stay as they are.</RowNote>
        {backups.map((entry) => (
          <ActionRow key={entry.name} label={backupTitle(entry, formatDate)} sub={backupDetails(entry)}>
            {entry.readable && pending?.name !== entry.name && (confirming === entry.name
              ? <span className="row-actions">
                  <button type="button" className="text-button" aria-disabled={busy} onClick={() => void choose(entry.name)}>Restore on next start</button>
                  <button type="button" className="text-button" onClick={() => setConfirming(null)}>Keep current</button>
                </span>
              : <button type="button" className="text-button" aria-label={`Restore ${backupTitle(entry, formatDate)}`} onClick={() => setConfirming(entry.name)}><RotateCcw aria-hidden="true" />Restore…</button>)}
          </ActionRow>
        ))}
      </FoldRow>}
    </TitledRows>
  )
}

const EVERY: [AutoBackups, string][] = [['daily', 'Every day'], ['weekly', 'Every week'], ['off', 'Off']]

/** Automatic backups cover every world, on their own, while the app runs; this sets how often. */
function AutoBackupsSetting({ list, onSaved }: { list: BackupList; onSaved: () => void }) {
  const [error, setError] = useState('')
  const save = async (auto_backups: AutoBackups) => {
    setError('')
    try { await api('/settings', { auto_backups }, 'PUT'); onSaved() } catch (failure) { setError(failure instanceof Error ? failure.message : 'That setting was not saved.') }
  }
  const last = list.last_auto_backup ? `Last one here: ${formatDate(`${list.last_auto_backup}Z`)}.` : 'The first one is made a few minutes after the app starts.'
  return <>
    <SettingRow label="Automatic backups" tip={`Every world is backed up on its own while the Companion runs, without reference pictures. The last 7 days and one a week for 4 weeks before are kept.${list.auto_backups === 'off' ? '' : ` ${last}`}`}>
      {(id) => <select id={id} value={list.auto_backups} onChange={(event) => void save(event.target.value as AutoBackups)}>
        {EVERY.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>}
    </SettingRow>
    {error && <RowNote><Notice tone="error">{error}</Notice></RowNote>}
  </>
}
