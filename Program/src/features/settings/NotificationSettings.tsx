import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import type { NotificationPreview, NotificationSettings as Values } from '../../types'
import { Notice } from '../../components/Feedback'
import { CountStepper, RowNote, SettingRow, SwitchRow, TitledRows } from '../../components/Rows'
import { minutesText, presetOptions } from '../../components/numberBounds'
import { currentPermission, permissionNote } from '../notifications/permission'
import { usePhoneStatus } from '../phone/phoneAccess'
import { PhonePush } from './PhonePush'
import { SectionPending } from '../../components/SectionPending'

const KEY = ['notification-settings']

const PREVIEWS: { value: NotificationPreview; label: string }[] = [
  { value: 'name', label: 'Name only' },
  { value: 'full', label: 'Name and what happened' },
  { value: 'private', label: 'Nothing personal' },
]

/** Settings and prompts here stay neutral whatever the character's traits (PRD C6, M4). */
export function NotificationSettings() {
  const client = useQueryClient()
  const settings = useQuery({ queryKey: KEY, queryFn: () => api<Values>('/notifications/settings') })
  const [result, setResult] = useState<{ tone: 'error'; text: string } | null>(null)
  const [permission, setPermission] = useState(currentPermission)
  const onPhone = !!usePhoneStatus().data?.remote
  const save = async (change: Partial<Values>) => {
    try {
      client.setQueryData(KEY, await api<Values>('/notifications/settings', change, 'PUT'))
      setResult(null)
      return true
    } catch (error) {
      setResult({ tone: 'error', text: error instanceof Error ? error.message : 'Not saved.' })
      return false
    }
  }
  const toggle = async (value: boolean) => {
    if (!value) return void save({ enabled: false })
    let state = currentPermission()
    if (state === 'default') state = await Notification.requestPermission()
    setPermission(state)
    if (state === 'granted') await save({ enabled: true })
  }
  if (!settings.data) return <SectionPending queries={[settings]} heading="notifications-heading" title="Notifications" />
  const data = settings.data
  const note = permissionNote(permission)
  return (
    <TitledRows id="notifications-heading" title="Notifications"
      tip={onPhone ? 'New posts and messages, with the same quiet hours and limits as on your PC. If several are waiting, you get one summary instead.'
        : 'New posts and messages while the Companion is open in a browser tab. If several are waiting, you get one summary instead. Paired phones can also get them while the app is closed.'}
      after={result && <Notice tone={result.tone}>{result.text}</Notice>}>
      {onPhone ? <PhonePush enabled={data.enabled} onEnable={() => save({ enabled: true })} /> : <>
        <SwitchRow label="Show desktop notifications" checked={data.enabled} disabled={!data.enabled && (permission === 'denied' || permission === 'unsupported')} onChange={(value) => void toggle(value)}
          tip="Turning this off also cancels any that are waiting, on paired phones too." />
        {note && !data.enabled && <RowNote>{note}</RowNote>}
      </>}
      <SettingRow label="What they show" tip="Choose Nothing personal if other people can see your screen or lock screen.">
        {(id) => <select id={id} value={data.preview} onChange={(event) => void save({ preview: event.target.value as NotificationPreview })}>
          {PREVIEWS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>}
      </SettingRow>
      <SettingRow label="Quiet from" tip="Nothing is shown in quiet hours, in your time zone. They can run past midnight. Use the same start and end for none.">
        {(id) => <TimeInput key={data.quiet_start} id={id} saved={data.quiet_start} save={(quiet_start) => save({ quiet_start })} />}
      </SettingRow>
      <SettingRow label="Quiet until">
        {(id) => <TimeInput key={data.quiet_end} id={id} saved={data.quiet_end} save={(quiet_end) => save({ quiet_end })} />}
      </SettingRow>
      <SettingRow label="Most a day">
        {(id) => <CountStepper id={id} label="Most notifications a day" value={data.daily_cap} min={1} max={6} onChange={(value) => void save({ daily_cap: value })} />}
      </SettingRow>
      <SettingRow label="Time between">
        {(id) => <select id={id} value={data.min_gap_minutes} onChange={(event) => void save({ min_gap_minutes: Number(event.target.value) })}>
          {presetOptions([30, 60, 120, 180, 240, 360, 720], data.min_gap_minutes, minutesText).map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>}
      </SettingRow>
    </TitledRows>
  )
}

/** A time of day, saved when you leave the box or press Enter, so a half-typed time is never saved. */
function TimeInput({ id, saved, save }: { id: string; saved: string; save: (value: string) => Promise<boolean> }) {
  const [draft, setDraft] = useState(saved)
  const commit = () => { if (!draft) setDraft(saved); else if (draft !== saved) void save(draft).then((ok) => { if (!ok) setDraft(saved) }) }
  return <input id={id} type="time" value={draft} onChange={(event) => setDraft(event.target.value)} onBlur={commit}
    onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); commit() } }} />
}
