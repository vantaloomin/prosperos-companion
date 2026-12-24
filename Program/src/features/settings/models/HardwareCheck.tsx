import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../../../api'
import { RefreshCw } from 'lucide-react'
import { Notice } from '../../../components/Feedback'
import { FoldRow, SectionTitle } from '../../../components/Rows'
import { CliLookRow } from './CliAccountPicker'
import { LocalPrograms } from './LocalPrograms'
import { HARDWARE_KEY, gb, useHardware, type HardwareReport, type HardwareWarning } from './hardware'

/** The graphics card and memory, as a row that opens to what fits. */
function HardwareRow({ data }: { data: HardwareReport }) {
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const { computer } = data
  const again = async () => {
    setBusy(true)
    try { client.setQueryData(HARDWARE_KEY, await api<HardwareReport>('/hardware?fresh=true')) } finally { setBusy(false) }
  }
  return <div className="backend-row"><FoldRow summary="What it can run" value={computer.gpus[0]?.name ?? 'No graphics card'}>
    <ul className="plain-list hardware-summary subtle">
      {computer.gpus.map(gpu => <li key={gpu.index}>{gpu.name}: {gb(gpu.memory_gb)}{gpu.used_gb != null && `, ${gb(gpu.used_gb)} in use now`}</li>)}
      <li>Memory: {computer.memory_gb ? gb(computer.memory_gb) : 'unknown'}, {computer.cores} processor threads</li>
      {computer.gpu_note && <li>{computer.gpu_note}</li>}
    </ul>
    <ul className="plain-list hardware-summary subtle">{data.can_run.map(line => <li key={line}>{line}</li>)}</ul>
    <div className="post-actions backend-actions"><button type="button" className="text-button" disabled={busy} onClick={() => void again()}><RefreshCw aria-hidden="true" />{busy ? 'Checking…' : 'Check again'}</button></div>
  </FoldRow></div>
}

/** Settings > Models: what this computer can run, the programs local models run in, and the sign-ins it has. A phone
 * sees only the last: the rest reads and starts things on the PC (companion/phone/access.py). */
export function ThisComputer({ remote }: { remote: boolean }) {
  const hardware = useHardware(!remote).data
  return <section className="settings-section form-stack" aria-labelledby="hardware-heading">
    <SectionTitle id="hardware-heading" title="This computer" tip="What models running here can expect from the graphics card and memory. Sizes are estimates." />
    {hardware && <Warnings warnings={hardware.warnings} />}
    <div className="row-list">{hardware && <HardwareRow data={hardware} />}<CliLookRow /></div>
    {!remote && <LocalPrograms />}
  </section>
}

/** In view while the rows are closed: a quiet line, or a box when there is something to press (Iris). */
function Warnings({ warnings }: { warnings: HardwareWarning[] }) {
  return <>
    <HardwareWarnings warnings={warnings.filter(warning => warning.action)} />
    {warnings.filter(warning => !warning.action).map(warning => <p key={warning.text} className="subtle hardware-line">{warning.text} {warning.after}</p>)}
  </>
}

/** Warnings for the setup in use; `area` keeps only those about one part, such as pictures. */
export function HardwareWarnings({ warnings, area }: { warnings: HardwareWarning[]; area?: HardwareWarning['area'] }) {
  const shown = area ? warnings.filter(warning => warning.area === area) : warnings
  return <>{shown.map(warning => <Notice key={warning.text} tone={warning.tone === 'warning' ? 'warning' : 'info'}>
    {warning.text}
    {warning.action && <UseFile action={warning.action} />}
    {warning.after && <span className="hardware-after">{warning.after}</span>}
  </Notice>)}</>
}

/** One press puts the backend on the model file that fits (Iris, 2026-10-28); the warning then clears. */
function UseFile({ action }: { action: NonNullable<HardwareWarning['action']> }) {
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const use = async () => {
    setBusy(true)
    try {
      await api(`/images/backends/${action.backend_id}`, { unet_name: action.unet_name }, 'PUT')
      await Promise.all([client.invalidateQueries({ queryKey: ['image-backends'] }), client.invalidateQueries({ queryKey: HARDWARE_KEY })])
    } finally { setBusy(false) }
  }
  return <span className="hardware-fix"><button type="button" className="button" aria-disabled={busy} onClick={() => { if (!busy) void use() }}>{action.label}</button></span>
}
