import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FolderOpen, Gauge, RefreshCw } from 'lucide-react'
import { api } from '../../../api'
import { shownPath, useRefetchOnFocus } from '../../../paths'
import { Notice } from '../../../components/Feedback'
import { Field, TextInput } from '../../../components/Fields'
import { FoldRow, SettingRow, SwitchRow } from '../../../components/Rows'

interface FoundModel { path: string; name: string; source: string; size_mb: number }
interface SuggestedModel { name: string; file: string; size_mb: number; memory_mb: number; page: string; licence: string; note: string }
interface BuiltinRecallView {
  enabled: boolean
  model_path: string
  state: 'off' | 'starting' | 'ready' | 'failed'
  message: string
  runtime: { version: string; installed: boolean; available: boolean; download_mb: number | null; downloading: boolean }
  models: FoundModel[]
  models_folder: string
  suggested: SuggestedModel[]
}
interface RecallTest { model: string; dimensions: number; scores: number[]; milliseconds: number; found_related: boolean }

const KEY = ['builtin-recall']
const OTHER = '__other__'
const failure = (error: unknown, fallback: string) => error instanceof Error ? error.message : fallback
const STATES = { off: '', starting: 'Loading…', ready: 'Running', failed: 'Stopped' }

type Run = (label: string, work: () => Promise<void>) => Promise<void>

/** Settings > Models: an embedding model the Companion runs itself with llama.cpp (companion/providers/builtin_recall.py). */
export function BuiltinRecall() {
  const client = useQueryClient()
  const query = useQuery({ queryKey: KEY, queryFn: () => api<BuiltinRecallView>('/models/builtin-recall'), refetchInterval: (state) => state.state.data?.state === 'starting' ? 1500 : false, staleTime: 0 })
  // A model file dropped in the folder shows up when the user comes back to the app.
  useRefetchOnFocus(query.refetch)
  const [path, setPath] = useState<string | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const data = query.data
  if (!data) return null
  const chosen = path ?? firstChoice(data)
  const run: Run = async (label, work) => {
    setBusy(label); setError('')
    try { await work() } catch (failed) { setError(failure(failed, 'That did not work.')) } finally { setBusy('') }
  }
  const update = (view: BuiltinRecallView) => client.setQueryData(KEY, view)
  const cannotStart = needsSetUp(data, chosen)
  return <div className="row-group">
    <h3 id="recall-heading" className="row-group-label">Built-in, on this computer</h3>
    <div className="row-list">
      <RecallSwitch data={data} chosen={chosen} busy={busy} run={run} onChange={update} cannotStart={cannotStart} />
      <div className="backend-row"><FoldRow summary="Its model" value={cannotStart ? 'Needs setting up' : modelName(data, chosen)}>
        <RuntimeStep data={data} busy={busy} run={run} onChange={update} />
        <ModelStep data={data} chosen={chosen} busy={busy} run={run} setPath={setPath} checking={query.isFetching} refresh={() => void query.refetch()} />
      </FoldRow></div>
      <TestRecall busy={busy} run={run} refresh={() => void query.refetch()} />
    </div>
    {data.enabled && chosen !== data.model_path && <UseThisModel busy={busy} chosen={chosen} run={run} onChange={update} />}
    {[failedLine(data), error].filter(Boolean).map(text => <Notice key={text} tone="error">{text}</Notice>)}
  </div>
}

/** Until one is saved, the first model found on this PC is the choice, so the switch can turn on. */
const firstChoice = (data: BuiltinRecallView) => data.model_path || data.models[0]?.path || ''
const needsSetUp = (data: BuiltinRecallView, chosen: string) => !data.enabled && (!data.runtime.installed || !chosen)
const failedLine = (data: BuiltinRecallView) => data.state === 'failed' ? data.message : ''
const modelName = (data: BuiltinRecallView, chosen: string) => data.models.find(model => model.path === chosen)?.name ?? shownPath(chosen)

interface StepProps { data: BuiltinRecallView; busy: string; run: Run }

function RuntimeStep({ data, busy, run, onChange }: StepProps & { onChange: (view: BuiltinRecallView) => void }) {
  const install = () => run('install', async () => { onChange(await api<BuiltinRecallView>('/models/builtin-recall/runtime', {})) })
  const { runtime } = data
  return <div className="form-stack">
    <h3 className="row-group-label">1. llama.cpp</h3>
    {runtime.installed && <p className="subtle">llama.cpp {runtime.version} is ready.</p>}
    {!runtime.installed && runtime.available && <div className="form-actions"><button type="button" className="button" onClick={() => void install()} disabled={!!busy}><Download size={15} aria-hidden="true" />{busy === 'install' ? 'Downloading…' : `Download llama.cpp (${runtime.download_mb} MB)`}</button><small>From llama.cpp's official releases, checked against a pinned checksum. MIT license.</small></div>}
    {!runtime.installed && !runtime.available && <p className="subtle">There is no llama.cpp download for this computer. Set COMPANION_LLAMA_SERVER to a llama-server you installed.</p>}
  </div>
}

function ModelStep({ data, chosen, busy, run, setPath, checking, refresh }: StepProps & { chosen: string; setPath: (path: string) => void; checking: boolean; refresh: () => void }) {
  const listed = data.models.some(model => model.path === chosen)
  const openFolder = () => run('folder', async () => { await api('/models/builtin-recall/open-folder', {}); refresh() })
  return <div className="form-stack">
    <h3 className="row-group-label">2. A model file</h3>
    <ul className="plain-list form-stack recall-files">
      {data.suggested.map(model => <li key={model.file}>
        <strong>{model.name}</strong> · {model.size_mb} MB download, about {model.memory_mb} MB of memory while running · {model.licence}
        <br /><span className="subtle">{model.note}</span> <a className="text-button" href={model.page} target="_blank" rel="noreferrer">Get {model.file}</a>
      </li>)}
    </ul>
    <p className="subtle">Put the file in the Companion's models folder, or use one LM Studio already downloaded.</p>
    <div className="form-actions"><button type="button" className="button" onClick={() => void openFolder()} disabled={!!busy}><FolderOpen size={15} aria-hidden="true" />Open models folder</button><small>{shownPath(data.models_folder)}</small></div>
    <Field label="Model file" hint={data.models.length ? 'Embedding models found on this PC.' : 'No embedding model found yet. Choose Another file to type its path.'}>{(id, hint) => (
      <select id={id} aria-describedby={hint} value={listed ? chosen : OTHER} onChange={event => setPath(event.target.value === OTHER ? '' : event.target.value)}>
        {data.models.map(model => <option key={model.path} value={model.path}>{model.name} ({model.source}, {model.size_mb} MB)</option>)}
        <option value={OTHER}>Another file…</option>
      </select>
    )}</Field>
    <div className="form-actions"><button type="button" className="text-button" aria-disabled={checking} onClick={() => { if (!checking) refresh() }}><RefreshCw size={15} aria-hidden="true" />{checking ? 'Checking…' : 'Check for models'}</button></div>
    {!listed && <TextInput label="Path to the model file" value={chosen} onChange={setPath} maxLength={1000} placeholder="C:\Models\embeddinggemma-2-Q8_0.gguf" hint="The full path of a .gguf embedding model." />}
  </div>
}

type SaveProps = Pick<StepProps, 'busy' | 'run'> & { chosen: string; onChange: (view: BuiltinRecallView) => void }

const saveRecall = ({ chosen, run, onChange }: SaveProps, enabled: boolean) =>
  run('save', async () => { onChange(await api<BuiltinRecallView>('/models/builtin-recall', { enabled, model_path: chosen }, 'PUT')) })

function RecallSwitch({ data, cannotStart, ...props }: SaveProps & { data: BuiltinRecallView; cannotStart: boolean }) {
  return <SwitchRow label="Use the built-in one" checked={data.enabled} disabled={!!props.busy || cannotStart} onChange={enabled => void saveRecall(props, enabled)}
    extra={data.enabled && <span className="row-value" role="status">{STATES[data.state]}</span>}
    tip="A small embedding model the Companion runs itself on this computer's processor, apart from LM Studio, KoboldCpp or Ollama. It needs llama.cpp and a model file. While it is on, it is used instead of any model picked above." />
}

function UseThisModel(props: SaveProps) {
  return <div className="form-actions"><button type="button" className="button" onClick={() => void saveRecall(props, true)} disabled={!!props.busy}>Use this model</button><small>Memories are re-read with it in the background.</small></div>
}

function TestRecall({ busy, run, refresh }: { busy: string; run: Run; refresh: () => void }) {
  const [test, setTest] = useState<RecallTest | null>(null)
  const check = () => run('test', async () => { setTest(null); setTest(await api<RecallTest>('/models/recall-test', {})); refresh() })
  return <>
    <SettingRow label="Test it" tip="Asks whatever finds memories now to match a question with two of them.">{id =>
      <button id={id} type="button" className="button" onClick={() => void check()} disabled={!!busy}><Gauge size={15} aria-hidden="true" />{busy === 'test' ? 'Testing…' : 'Test'}</button>}</SettingRow>
    {test && <p className="setting-row row-note" role="status">{test.found_related ? 'It matched the question with the right memory.' : 'It answered, but matched the wrong memory. Try another model.'} {test.model}, {test.dimensions} numbers per text, {test.milliseconds} ms.</p>}
  </>
}
