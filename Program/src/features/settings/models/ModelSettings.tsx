import { Fragment, useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Pencil, PlugZap, Plus, Trash2 } from 'lucide-react'
import { api } from '../../../api'
import { Notice } from '../../../components/Feedback'
import { FoldRow, SectionTitle, SettingRow } from '../../../components/Rows'
import { useReturnFocus } from '../../../components/returnFocus'
import { modelIsReady } from '../../setup/justReady'
import { HARDWARE_KEY, useHardware } from './hardware'
import { LaunchFor } from './LocalPrograms'
import { ModelUsage } from './ModelUsage'
import { useModelUsage } from './usage'
import { ProfileEditor } from './ProfileEditor'
import { ModelMix } from './ModelMix'
import { WorldModelPick } from './WorldModelPick'
import { ReadyCard, UseBuiltin } from '../../ready/ReadyCard'
import { isActive } from '../../ready/readyText'
import { useReady } from '../../ready/useReady'
import { jobChoice } from './routing'
import { isRecall, type ModelJob, type ModelProfile, type ModelsOverview } from './types'

const KEY = ['models']
type Result = { tone: 'info' | 'error'; text: string } | null
const failure = (error: unknown, fallback: string) => error instanceof Error ? error.message : fallback

type Editing = string | 'new' | 'new-recall' | null
interface Shared { overview: ModelsOverview; editing: Editing; setEditing: (value: Editing) => void; refresh: (data?: ModelsOverview) => void }

/** Settings > Models (ported from Prospero's Study): text profiles, which does each job, then what finds memories.
 * `onCreate` is there while there is no companion: the first model saved leads on to creating them. `builtin` is
 * built-in recall, on the PC only. */
export function ModelSettings({ onCreate, builtin }: { onCreate?: () => void; builtin?: ReactNode }) {
  const client = useQueryClient()
  const query = useQuery({ queryKey: KEY, queryFn: () => api<ModelsOverview>('/models') })
  const [editing, setEditing] = useState<Editing>(null)
  const refresh = (data?: ModelsOverview) => {
    if (data) client.setQueryData(KEY, data)
    void client.invalidateQueries({ queryKey: KEY })
    void client.invalidateQueries({ queryKey: ['connection'] })
    void client.invalidateQueries({ queryKey: HARDWARE_KEY })
  }
  if (!query.data) return null
  const shared: Shared = { overview: query.data, editing, setEditing, refresh }
  return <><TextProfiles {...shared} onCreate={onCreate} /><JobAssignments {...shared} /><RecallProfiles {...shared} builtin={builtin} /></>
}

function TextProfiles({ onCreate, ...shared }: Shared & { onCreate?: () => void }) {
  const profiles = shared.overview.profiles.filter(profile => !isRecall(profile.config))
  return <section className="settings-section form-stack" aria-labelledby="models-heading">
    <SectionTitle id="models-heading" title="Your models"
      tip="Each one is a service, a model and its key: a hosted service, your Claude or ChatGPT plan, or a model running on this computer. Saving never contacts the service." />
    <ReadyCard hasProfiles={profiles.length > 0} />
    <NoModelYet show={profiles.length === 0 && shared.editing !== 'new'} />
    <ProfileList {...shared} profiles={profiles} adding="new" onward={profiles.some(profile => profile.ready) ? undefined : onCreate} />
  </section>
}

/** What finds memories gets profiles of its own, so its service is chosen apart from the one that writes. */
function RecallProfiles({ builtin, ...shared }: Shared & { builtin?: ReactNode }) {
  const profiles = shared.overview.profiles.filter(profile => isRecall(profile.config))
  return <section className="settings-section form-stack" aria-labelledby="recall-profiles-heading">
    <SectionTitle id="recall-profiles-heading" title="Finding memories"
      tip="Finds related memories even when the words differ, using a small embedding model: one in Ollama or LM Studio, OpenAI, a compatible service, or the built-in one. Without any, memories are found by their words." />
    <ProfileList {...shared} profiles={profiles} adding="new-recall">
      {profiles.length > 0 && <RecallChoice overview={shared.overview} profiles={profiles} onChanged={shared.refresh} />}
    </ProfileList>
    {builtin}
  </section>
}

/** While "Set it up for me" downloads, its card stands in for this line. */
function NoModelYet({ show }: { show: boolean }) {
  const ready = useReady().data
  if (!show || isActive(ready) || ready?.status === 'ready') return null
  return <p className="subtle">No model yet. Until you add one, your messages are saved and replies wait.</p>
}

/** Where most people start: their own graphics card when they have one, else Claude. */
const useStartingProvider = () => useHardware().data?.computer.gpus.length ? 'local' as const : 'anthropic' as const


interface ListProps extends Shared { profiles: ModelProfile[]; adding: 'new' | 'new-recall'; onward?: () => void; children?: ReactNode }

/** The profiles as rows that open, then the one that adds another. `onward` follows the first model that can write,
 * once it is saved. */
function ProfileList({ profiles, adding, onward, children, overview, editing, setEditing, refresh }: ListProps) {
  const addButton = useReturnFocus<HTMLButtonElement>(editing === adding)
  const [result, setResult] = useState<Result>(null)
  const start = useStartingProvider()
  const recall = adding === 'new-recall'
  const done = (saved?: ModelProfile) => {
    setEditing(null)
    if (!saved) return
    setResult({ tone: 'info', text: `${saved.name} saved.` })
    refresh()
    if (saved.ready && onward) { modelIsReady(saved.name); onward() }
  }
  const row = { overview, setEditing, done, refresh, setResult }
  return <>
    <div className="row-list">
      {children}
      {profiles.map(profile => <ProfileRow key={profile.id} profile={profile} editing={editing === profile.id} {...row} />)}
      {editing !== adding && <button ref={addButton} type="button" className="setting-row link-row" onClick={() => { setResult(null); setEditing(adding) }}>
        <Plus aria-hidden="true" /><span className="setting-row-label">{recall ? 'Add a model that finds memories' : 'Add a model'}</span></button>}
    </div>
    {editing === adding && <ProfileEditor recall={recall} start={recall ? undefined : start} others={overview.profiles} onDone={done} />}
    {profiles.map(profile => <UseBuiltin key={profile.id} profileId={profile.id} />)}
    {result && <Notice tone={result.tone}>{result.text}</Notice>}
  </>
}

function RecallChoice({ overview, profiles, onChanged }: { overview: ModelsOverview; profiles: ModelProfile[]; onChanged: (data?: ModelsOverview) => void }) {
  const [error, setError] = useState('')
  const change = async (profileId: string) => {
    setError('')
    try { onChanged(await api<ModelsOverview>('/models/routes', { job: 'recall', profile_id: profileId || null }, 'PUT')) } catch (problem) { setError(failure(problem, 'Not changed.')) }
  }
  return <>
    <SettingRow label="Found by" tip="The built-in one, when it is on, is used instead.">{(id) => <select id={id} value={overview.routes.recall ?? ''} onChange={event => void change(event.target.value)}>
      <option value="">Their words only</option>
      {profiles.filter(profile => profile.recall_ready).map(profile => <option key={profile.id} value={profile.id}>{profile.name}</option>)}
    </select>}</SettingRow>
    {error && <Notice tone="error">{error}</Notice>}
  </>
}

function keyLine(profile: ModelProfile) {
  if (!profile.has_saved_key) return ''
  return profile.key_shared_with?.length ? ` · key shared with ${profile.key_shared_with.join(', ')}` : ' · key saved'
}

function modelLine(profile: ModelProfile) {
  const { config } = profile
  const model = isRecall(config) ? config.embedding_model || 'choose an embedding model to finish' : config.model || 'choose a model to finish'
  return `${config.resource_group === 'builtin-chat' ? 'Built-in' : profile.provider_name} · ${model}`
}

function whereLine({ config }: ModelProfile) {
  if (config.provider === 'codex') return 'Codex CLI login'
  return config.provider === 'claude_code' ? 'Claude Code login' : config.base_url
}

/** The row's quiet value: what it does now, so the one that writes the chat is plain to see while closed. */
function jobsValue(jobs: ModelJob[]) {
  if (!jobs.length) return ''
  if (jobs[0].key === 'recall') return 'In use'
  return jobs.length === 1 ? jobs[0].name : `${jobs[0].name} + ${jobs.length - 1}`
}

function removeQuestion(profile: ModelProfile, jobs: ModelJob[]) {
  const key = profile.key_shared_with?.length ? 'Its saved key stays, since another model uses it' : 'Its saved key is removed from your keychain'
  return `Delete ${profile.name}? ${key}${jobs.length ? ', and its jobs go back to the conversation model' : ''}.`
}

interface RowProps { profile: ModelProfile; editing: boolean; overview: ModelsOverview; setEditing: (value: Editing) => void; done: (saved?: ModelProfile) => void; refresh: (data?: ModelsOverview) => void; setResult: (result: Result) => void }

function ProfileRow({ profile, editing, overview, setEditing, done, refresh, setResult }: RowProps) {
  const [open, setOpen] = useState(false)
  const jobs = overview.jobs.filter(job => overview.routes[job.key] === profile.id)
  return <div className="backend-row">
    <FoldRow summary={profile.name} sub={modelLine(profile)} value={jobsValue(jobs)} open={open || editing} onToggle={next => { setOpen(next); if (!next && editing) setEditing(null) }}>
      {editing ? <ProfileEditor profile={profile} others={overview.profiles} onDone={done} />
        : <ProfileDetails profile={profile} jobs={jobs} onEdit={() => setEditing(profile.id)} onCopied={setEditing} onChanged={refresh} setResult={setResult} />}
    </FoldRow>
  </div>
}

function ProfileDetails({ profile, jobs, onEdit, onCopied, onChanged, setResult }: { profile: ModelProfile; jobs: ModelJob[]; onEdit: () => void; onCopied: (id: string) => void; onChanged: (data?: ModelsOverview) => void; setResult: (result: Result) => void }) {
  const [busy, setBusy] = useState(false)
  const [check, setCheck] = useState<{ count: number; note?: string } | null>(null)
  const { usage, refresh } = useModelUsage(profile)
  const run = async (work: () => Promise<void>) => { setBusy(true); try { await work() } catch (error) { setResult({ tone: 'error', text: failure(error, 'That did not work.') }) } finally { setBusy(false) } }
  const verify = () => run(async () => { setCheck(null); const found = await api<{ models: string[]; note?: string }>(`/models/profiles/${profile.id}/check`, {}); setCheck({ count: found.models.length, note: found.note }); void refresh() })
  // Another model on the same service: a copy with the same key and settings, open for its model to be changed.
  const copy = () => run(async () => { const made = await api<ModelProfile>(`/models/profiles/${profile.id}/duplicate`, {}); onChanged(); setResult(null); onCopied(made.id) })
  const remove = () => {
    if (!window.confirm(removeQuestion(profile, jobs))) return
    void run(async () => { onChanged(await api<ModelsOverview>(`/models/profiles/${profile.id}`, undefined, 'DELETE')); setResult({ tone: 'info', text: `${profile.name} deleted.` }) })
  }
  return <>
    <p className="subtle model-where">{whereLine(profile)}{keyLine(profile)}</p>
    {jobs.length > 1 && <p className="subtle">Does: {jobs.map(job => job.name).join(', ')}</p>}
    <ModelUsage usage={usage} />
    {check && <p className="subtle" role="status">{checkLine(check)}</p>}
    <div className="post-actions backend-actions">
      <button type="button" className="text-button" onClick={onEdit} aria-label={`Edit ${profile.name}`}><Pencil aria-hidden="true" />Edit</button>
      <button type="button" className="text-button" onClick={() => void verify()} disabled={busy}><PlugZap aria-hidden="true" />{busy ? 'Checking…' : 'Test connection'}</button>
      <button type="button" className="text-button" onClick={() => void copy()} disabled={busy} aria-label={`Add another model like ${profile.name}`}><Copy aria-hidden="true" />Add another like this</button>
      <button type="button" className="text-button danger-text" onClick={remove} disabled={busy} aria-label={`Delete ${profile.name}`}><Trash2 aria-hidden="true" />Delete</button>
      <LaunchFor id={profile.id} />
    </div>
  </>
}

const checkLine = ({ count, note }: { count: number; note?: string }) => ['Connected', count && `${count} models`, note].filter(Boolean).join(' · ')

/** While the Mix answers in chat, the Conversation profile still does the other jobs (Iris). */
function jobHint(overview: ModelsOverview, job: ModelJob) {
  const mix = overview.mix?.chat
  const ready = new Set(overview.profiles.filter(profile => profile.ready).map(profile => profile.id))
  const count = mix?.enabled ? mix.profile_ids.filter(id => ready.has(id)).length : 0
  return job.key === 'chat' && count > 1 ? `Mix is on, so replies come from ${count} models. Other jobs use this one.` : job.detail
}

function JobAssignments({ overview, refresh: onChanged }: Shared) {
  const [error, setError] = useState('')
  const ready = overview.profiles.filter(profile => profile.ready)
  if (!ready.some(profile => !isRecall(profile.config))) return null
  const changed = (data?: ModelsOverview) => { setError(''); onChanged(data) }
  const change = async (job: ModelJob, profileId: string) => {
    try { changed(await api<ModelsOverview>('/models/routes', { job: job.key, profile_id: profileId || null }, 'PUT')) } catch (problem) { setError(failure(problem, 'Not changed.')) }
  }
  return <section className="settings-section form-stack" aria-labelledby="routes-heading">
    <SectionTitle id="routes-heading" title="Which model does what" tip="The conversation model does every job until you give a job its own." />
    <div className="row-list">
      <WorldModelPick overview={overview} onChanged={changed} onError={setError} />
      {overview.jobs.filter(job => job.key !== 'recall').map(job => <Fragment key={job.key}>
        <SettingRow label={job.name} tip={jobHint(overview, job)}>{(id) => <JobSelect id={id} overview={overview} job={job} ready={ready} onPick={profileId => void change(job, profileId)} />}</SettingRow>
        {job.key === 'chat' && !overview.world?.own && <ModelMix overview={overview} onChanged={changed} onError={setError} />}
      </Fragment>)}
    </div>
    {error && <Notice tone="error">{error}</Notice>}
  </section>
}

function JobSelect({ id, overview, job, ready, onPick }: { id: string; overview: ModelsOverview; job: ModelJob; ready: ModelProfile[]; onPick: (profileId: string) => void }) {
  const choice = jobChoice(overview, job.key)
  return <select id={id} value={choice.value} onChange={event => onPick(event.target.value)}>
    <option value="">{job.key === 'chat' ? 'None' : 'Same as conversation'}</option>
    {ready.map(profile => <option key={profile.id} value={profile.id}>{profile.name}</option>)}
  </select>
}
