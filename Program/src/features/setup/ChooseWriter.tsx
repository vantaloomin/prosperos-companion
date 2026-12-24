import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import type { View } from '../../companion'
import { Notice } from '../../components/Feedback'
import { Field, TextInput } from '../../components/Fields'
import { ConfirmDownload } from '../ready/ConfirmDownload'
import { DownloadProgress } from '../ready/DownloadProgress'
import { isActive, modelOf, size, type ReadyView } from '../ready/readyText'
import { useReady, useReadyActions } from '../ready/useReady'
import { usePhoneStatus } from '../phone/phoneAccess'
import { useCliAccounts } from '../settings/models/useCliAccounts'
import { startingAccount } from '../settings/models/cliAccounts'
import { applyDiscovered, profileReady, typedModelSettings, type Discovery } from '../settings/models/discovery'
import { HARDWARE_KEY, useHardware } from '../settings/models/hardware'
import { KeyInput } from '../settings/models/KeyInput'
import { ModelCombobox } from '../settings/models/ModelCombobox'
import { costLine, familyName, recommendedModel } from '../settings/models/recommended'
import { cliProviders, providers, type ModelProfile, type ProfileConfig, type Provider } from '../settings/models/types'
import { useDiscovery } from '../settings/models/useDiscovery'
import { useOtherTab } from '../worlds/useOtherTab'
import { SETTINGS_LINE } from '../worlds/tabsText'
import { LOCAL_APPS, SERVICES, WRITERS, answersConfig, chosenName, startingWriter, type Answers, type LocalApp, type Writer } from './setupText'
import { modelIsReady } from './justReady'

/** The first run's one technical step, without the technical page: who writes their replies. One answer is already
 * picked, its model too, and Continue checks the key, saves and goes on to creating the companion. */
export function ChooseWriter({ go }: { go: (view: View) => void }) {
  const remote = !!usePhoneStatus().data?.remote
  const otherTab = useOtherTab()
  return (
    <section className="page choose-writer">
      <h1>Choose who writes for them</h1>
      {remote || otherTab
        ? <><p>{otherTab ? SETTINGS_LINE : 'Your PC keeps the models and their keys, so choose there.'}</p><SkipButton go={go} /></>
        : <Writers go={go} />}
    </section>
  )
}

function SkipButton({ go }: { go: (view: View) => void }) {
  return <button type="button" className="text-button" onClick={() => go('character')}>Skip for now</button>
}

const START: Omit<Answers, 'writer' | 'plan' | 'planFolder'> = { service: 'openrouter', app: 'lmstudio', address: LOCAL_APPS.lmstudio.address }

/** The answers, with the app's own picks standing until the user changes them. */
function useAnswers(ready: ReadyView | undefined) {
  const [picked, setPicked] = useState<Partial<Answers>>({})
  const accounts = useCliAccounts().data?.accounts.filter((account) => account.provider === 'claude_code' && account.signed_in) ?? []
  const account = startingAccount(accounts)
  const answers: Answers = { ...START, writer: startingWriter(ready), plan: !!account, planFolder: account?.account_dir ?? '', ...picked }
  return { answers, hasPlan: !!account, set: (change: Partial<Answers>) => setPicked((old) => ({ ...old, ...change })) }
}

type Form = ReturnType<typeof useForm>

interface Checked { config: ProfileConfig; found: Discovery | null }

/** One connection: its key, what the service listed, and the model picked from it. */
function useForm(answers: Answers, onSaved: (name: string) => void) {
  const client = useQueryClient()
  const discovery = useDiscovery()
  const [key, setKey] = useState('')
  const [config, setConfig] = useState<ProfileConfig | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  // Leaving the key box and pressing Continue share one check.
  const checking = useRef<Promise<Checked | null> | null>(null)
  const reset = () => { discovery.reset(); checking.current = null; setConfig(null); setError('') }
  const check = () => {
    if (checking.current) return checking.current
    const asked = answersConfig(answers)
    const work: Promise<Checked | null> = discovery.connect(asked, key).then((found) => {
      if (checking.current !== work) return null
      if (!found) { checking.current = null; return null }
      const next = applyDiscovered(found, asked)
      setConfig(next)
      return { config: next, found }
    })
    checking.current = work
    return work
  }
  const submit = async () => {
    setSaving(true); setError('')
    try {
      const checked = config?.model ? { config, found: discovery.result } : await check()
      if (!checked) return
      const name = await saveWriter(checked, key)
      for (const queryKey of [['connection'], ['models'], HARDWARE_KEY]) void client.invalidateQueries({ queryKey })
      onSaved(name)
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'That was not saved. Try again.') } finally { setSaving(false) }
  }
  const change = (value: string) => { reset(); setKey(value) }
  return { key, change, config: config ?? answersConfig(answers), setConfig, discovery, check, submit, saving, error }
}

/** The new profile, doing the conversation (and so every job without one of its own). */
async function saveWriter({ config, found }: Checked, key: string): Promise<string> {
  if (!profileReady(config)) throw new Error(found?.models.length ? 'Pick a model.' : found?.note ?? 'The service listed no models.')
  const name = chosenName(config.model, found?.model_details ?? [])
  const saved = await api<ModelProfile>('/models/profiles', { name, config, api_key: key.trim() || null })
  await api('/models/routes', { job: 'chat', profile_id: saved.id }, 'PUT')
  return name
}

function Writers({ go }: { go: (view: View) => void }) {
  const ready = useReady()
  const { answers, hasPlan, set } = useAnswers(ready.data)
  const [own, setOwn] = useState(false)
  const form = useForm(answers, (name) => { modelIsReady(name); go('character') })
  if (ready.isPending) return null
  const change = (next: Partial<Answers>) => { form.change(''); set(next) }
  const downloads = answers.writer === 'computer' && !own && !!ready.data && (ready.data.pick.fits || ready.data.status !== 'idle')
  const bodies: Record<Writer, ReactNode> = {
    claude: <ClaudeFields answers={answers} hasPlan={hasPlan} change={change} form={form} />,
    service: <ServiceFields answers={answers} change={change} form={form} />,
    computer: downloads ? <Download view={ready.data as ReadyView} go={go} onOwn={() => setOwn(true)} /> : <ComputerFields answers={answers} change={change} form={form} />,
  }
  const submit = (event: FormEvent) => { event.preventDefault(); if (!form.saving) void form.submit() }
  return (
    <form className="form-stack" onSubmit={submit}>
      <div className="row-list" role="radiogroup" aria-label="Who writes for them">
        {WRITERS.map((writer) => <div key={writer.id}>
          <label className="setting-row radio-row"><input type="radio" name="writer" checked={answers.writer === writer.id} onChange={() => change({ writer: writer.id, ...(writer.id === 'computer' ? { address: LOCAL_APPS[answers.app].address } : { address: '' }) })} />
            <span className="setting-row-label">{writer.label}</span></label>
          {answers.writer === writer.id && <div className="writer-body form-stack">{bodies[writer.id]}</div>}
        </div>)}
      </div>
      {form.error && <Notice tone="error">{form.error}</Notice>}
      <div className="form-actions">
        {/* Focus stays in the key box while Continue is pressed, so the model box doesn't push the button away. */}
        {!downloads && <button type="submit" className="button primary" disabled={form.saving} onMouseDown={(event) => event.preventDefault()}>{form.saving ? 'Checking…' : 'Continue'}</button>}
        <SkipButton go={go} />
      </div>
    </form>
  )
}

interface FieldsProps { answers: Answers; change: (next: Partial<Answers>) => void; form: Form }

function ClaudeFields({ answers, hasPlan, change, form }: FieldsProps & { hasPlan: boolean }) {
  return <>
    {hasPlan && <div className="segmented" role="radiogroup" aria-label="How to use Claude">
      {([[true, 'Use my Claude plan'], [false, 'Use an API key']] as const).map(([plan, label]) => <label key={label}>
        <input type="radio" className="visually-hidden" name="claude-way" checked={answers.plan === plan} onChange={() => change({ plan })} /><span>{label}</span></label>)}
    </div>}
    <Connection form={form} />
  </>
}

function ServiceFields({ answers, change, form }: FieldsProps) {
  return <>
    <Field label="Service">{(id) => <select id={id} value={answers.service} onChange={(event) => change({ service: event.target.value as Provider })}>
      {SERVICES.map((service) => <option key={service} value={service}>{providers[service].name}</option>)}
    </select>}</Field>
    {answers.service === 'compatible' && <Address answers={answers} change={change} placeholder="https://api.deepseek.com/v1" />}
    <Connection form={form} />
  </>
}

function ComputerFields({ answers, change, form }: FieldsProps) {
  const hardware = useHardware().data
  return <>
    <Field label="App">{(id) => <select id={id} value={answers.app} onChange={(event) => { const app = event.target.value as LocalApp; change({ app, address: LOCAL_APPS[app].address }) }}>
      {Object.entries(LOCAL_APPS).map(([app, { label }]) => <option key={app} value={app}>{label}</option>)}
    </select>}</Field>
    <Address answers={answers} change={change} placeholder={LOCAL_APPS[answers.app].address} />
    {hardware && !hardware.computer.gpus.length && <p className="subtle">{hardware.can_run[0]}</p>}
    <Connection form={form} />
  </>
}

function Address({ answers, change, placeholder }: Omit<FieldsProps, 'form'> & { placeholder: string }) {
  return <TextInput label="Address" value={answers.address} maxLength={500} placeholder={placeholder} onChange={(address) => change({ address })} />
}

/** The key, where the service needs one, and the model. */
function Connection({ form }: { form: Form }) {
  const { config, discovery } = form
  const keyless = cliProviders.includes(config.provider) || config.provider === 'local' || config.provider === 'kobold'
  return <>
    {!keyless && <KeyInput key={config.provider} provider={config.provider} value={form.key} onChange={form.change} error={discovery.keyError} optional={config.provider === 'compatible'}
      onBlur={() => { if (form.key.trim() && !discovery.keyError && !discovery.error) void form.check() }} />}
    {discovery.error && <Notice tone="error">{discovery.error}</Notice>}
    <ModelChoice form={form} />
  </>
}

/** Named by family until the service has listed its own, then the app's pick with the rest behind it. */
function ModelChoice({ form: { config, discovery, setConfig } }: { form: Form }) {
  const models = discovery.result?.model_details ?? []
  const cost = costLine(config, models)
  if (!discovery.result && config.provider !== 'compatible') {
    const line = [newest(familyName(config.provider)), cost].filter(Boolean).join(' · ')
    return line ? <p className="subtle">{line}</p> : null
  }
  return <div><ModelCombobox label="Model" models={models} value={config.model} recommended={recommendedModel(config.provider, models)?.id} placeholder="Search, or type an ID" onChange={(id) => setConfig(typedAs(id, config, models))} />
    {cost && <p className="subtle model-cost">{cost}</p>}</div>
}

const newest = (family: string) => family && `Newest ${family}`
const typedAs = (id: string, config: ProfileConfig, models: Parameters<typeof typedModelSettings>[2]) => ({ ...config, ...typedModelSettings(id, config, models) })

/** "Set it up for me": the only thing here that starts a download, and they can go on while it runs. */
function Download({ view, go, onOwn }: { view: ReadyView; go: (view: View) => void; onOwn: () => void }) {
  const [asking, setAsking] = useState(false)
  const { use } = useReadyActions()
  const create = (work?: () => Promise<unknown>) => <div className="form-actions">
    <button type="button" className="button primary" onClick={() => void Promise.resolve(work?.()).then(() => go('character'), () => {})}>Create your companion</button>
  </div>
  if (view.status === 'ready') return <><p className="subtle" role="status">{modelOf(view).name} is ready</p>{create(view.in_use ? undefined : use)}</>
  if (isActive(view)) return <><DownloadProgress view={view} />{view.status !== 'cancelled' && create()}</>
  return <>
    <p className="subtle">{view.pick.name} runs on your graphics card. Free, and your chats stay here. {size(view.pick.bytes)} to download.</p>
    <div className="form-actions">
      <button type="button" className="button primary" onClick={() => setAsking(true)}>Set it up for me</button>
      <button type="button" className="text-button" onClick={onOwn}>I already run LM Studio, Ollama or KoboldCpp</button>
    </div>
    {asking && <ConfirmDownload view={view} onClose={() => setAsking(false)} />}
  </>
}
