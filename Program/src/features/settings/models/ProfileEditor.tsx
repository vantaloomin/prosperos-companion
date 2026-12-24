// The profile form adapted from prosperos-study src/features/models/ProfileEditor.tsx, ModelDiscovery.tsx and
// useModelDiscovery.ts at bbcbde4. It opens in place in Settings rather than in a dialog.
import { useState, type FormEvent, type ReactNode } from 'react'
import { Check, PlugZap } from 'lucide-react'
import { api } from '../../../api'
import { Notice } from '../../../components/Feedback'
import { Field, TextInput } from '../../../components/Fields'
import { CliAccountPicker } from './CliAccountPicker'
import { folderExample } from './cliAccounts'
import { GenerationSettings } from './GenerationSettings'
import { generationShort, generationSummary } from './budgets'
import { FoldRow, SettingRow } from '../../../components/Rows'
import { ModelCombobox } from './ModelCombobox'
import { applyDiscovered, profileReady, recallReady, reusableKey, savedKeyApplies, typedModelSettings } from './discovery'
import { KeyInput } from './KeyInput'
import { costLine, modelTitle, recommendedModel } from './recommended'
import { useDiscovery } from './useDiscovery'
import { shownPath } from '../../../paths'
import { cliProviders, configFor, embeddingProviders, isRecall, providerOrder, providers, recallConfigFor, type ModelProfile, type ProfileConfig, type Provider } from './types'

const failure = (error: unknown, fallback: string) => error instanceof Error ? error.message : fallback

type Patch = (change: Partial<ProfileConfig>) => void
type Discovered = ReturnType<typeof useDiscovery>

function useSave(profile: ModelProfile | undefined, onDone: (saved?: ModelProfile) => void) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const save = async (body: { name: string; config: ProfileConfig; api_key: string | null; share_key?: boolean }) => {
    if (saving) return
    setSaving(true); setError('')
    try {
      onDone(profile
        ? await api<ModelProfile>(`/models/profiles/${profile.id}`, { ...body, expected_revision: profile.revision }, 'PUT')
        : await api<ModelProfile>('/models/profiles', body))
    } catch (problem) { setError(failure(problem, 'The profile was not saved.')) } finally { setSaving(false) }
  }
  return { saving, error, save }
}

function useProfileForm(profile: ModelProfile | undefined, recall: boolean, others: ModelProfile[], start: Provider) {
  const fresh = recall ? recallConfigFor : configFor
  const [name, setName] = useState<string | null>(profile?.name ?? null)
  const [config, setConfig] = useState<ProfileConfig>(profile?.config ?? fresh(start))
  const [key, setKey] = useState('')
  const [shareKey, setShareKey] = useState(true)
  const discovery = useDiscovery(profile)
  const patch: Patch = (change) => { if (change.base_url !== undefined || change.cli_account_dir !== undefined || change.cli_path !== undefined) discovery.reset(); setConfig(current => ({ ...current, ...change })) }
  const changeProvider = (provider: Provider) => { discovery.reset(); setConfig(fresh(provider)); setKey('') }
  const changeKey = (value: string) => { discovery.reset(); setKey(value) }
  const test = async () => { const result = await discovery.connect(config, key); if (result) setConfig(current => isRecall(current) ? current : applyDiscovered(result, current)) }
  const shownName = name ?? nameFor(config, discovery)
  return { name: shownName, setName, config, key, discovery, found: discovery.result?.location, patch, changeProvider, changeKey, test, ...readiness(profile, config, key, others),
    shareKey, setShareKey, body: { name: shownName.trim(), config, api_key: key.trim() || null, share_key: shareKey } }
}

/** A new profile is named after its model until the user names it. */
function nameFor(config: ProfileConfig, discovery: Discovered) {
  const id = isRecall(config) ? config.embedding_model ?? '' : config.model
  const listed = discovery.result?.model_details?.find(model => model.id === id)
  return (listed ? modelTitle(listed) : id).slice(0, 120)
}

function keyState(profile: ModelProfile | undefined, config: ProfileConfig, others: ModelProfile[]) {
  const savedKey = savedKeyApplies(profile?.config, profile?.has_saved_key ?? false, config)
  return { savedKey, reused: savedKey ? undefined : reusableKey(others, config, profile?.id), sharedWith: savedKey ? profile?.key_shared_with ?? [] : [] }
}

function readiness(profile: ModelProfile | undefined, config: ProfileConfig, key: string, others: ModelProfile[]) {
  const { savedKey, reused, sharedWith } = keyState(profile, config, others)
  const ready = isRecall(config) ? recallReady(config) : profileReady(config)
  return { savedKey, reused: reused?.name, sharedWith, ready, canSave: ready || !!key.trim() || savedKey || !!reused, keyless: cliProviders.includes(config.provider) }
}

/** A text profile writes; a recall profile (`recall`) only makes embeddings, so recall can use a different service. */
export function ProfileEditor({ profile, recall = false, others, start = 'local', onDone }: { profile?: ModelProfile; recall?: boolean; others: ModelProfile[]; /** The provider a new profile opens on. */ start?: Provider; onDone: (saved?: ModelProfile) => void }) {
  const form = useProfileForm(profile, recall || (!!profile && isRecall(profile.config)), others, start)
  const saving = useSave(profile, onDone)
  const { config, patch, discovery } = form
  const recalls = isRecall(config)
  const submit = (event: FormEvent) => { event.preventDefault(); if (form.canSave) void saving.save(form.body) }
  return <form className="model-profile-editor form-stack" onSubmit={submit} aria-label={formLabel(profile, recalls)}>
    <ProviderPicker selected={config.provider} choices={recalls ? embeddingProviders : providerOrder} onChange={form.changeProvider} />
    <ConnectionFields config={config} patch={patch} fresh={!profile} keyEntry={{ saved: form.savedKey, reused: form.reused, sharedWith: form.sharedWith, value: form.key, onChange: form.changeKey, share: form.shareKey, onShare: form.setShareKey }} found={form.found} keyError={discovery.keyError} />
    <ModelDiscovery config={config} discovery={discovery} onTest={() => void form.test()} />
    <ModelFields config={config} patch={patch} discovery={discovery} name={<TextInput label="Profile name" value={form.name} onChange={form.setName} maxLength={120} placeholder={recalls ? 'Ollama embeddings…' : 'Everyday chat, careful drafting…'} />} />
    <SaveActions ready={form.ready} recall={recalls} keyless={form.keyless} typed={!!form.key.trim()} canSave={form.canSave} saving={saving.saving} error={saving.error} onCancel={() => onDone()} />
  </form>
}

const formLabel = (profile: ModelProfile | undefined, recall: boolean) => profile ? `Edit ${profile.name}` : recall ? 'New recall profile' : 'New model profile'

function ModelFields({ name, ...fields }: { config: ProfileConfig; patch: Patch; discovery: Discovered; name: ReactNode }) {
  if (isRecall(fields.config)) return <><EmbeddingFields {...fields} />{name}</>
  return <><ModelField {...fields} />{name}<MoreSettings {...fields} /></>
}

/** "the key" only once one is typed: a borrowed or already saved key is not what Save stores (Iris). */
function missingLine(model: string, canSave: boolean, typed: boolean, keyless: boolean) {
  if (canSave) return `You can save ${typed ? 'the key' : 'it'} now and choose ${model} later. A profile does nothing until it has one.`
  return `${keyless ? 'Choose' : 'Add a key or choose'} ${model} to save.`
}

function SaveActions({ ready, recall, keyless, typed, canSave, saving, error, onCancel }: { ready: boolean; recall: boolean; keyless: boolean; typed: boolean; canSave: boolean; saving: boolean; error: string; onCancel: () => void }) {
  return <>
    {!ready && <p className="subtle">{missingLine(recall ? 'an embedding model' : 'a model', canSave, typed, keyless)}</p>}
    {error && <Notice tone="error">{error}</Notice>}
    <div className="form-actions"><button type="submit" className="button primary" disabled={!canSave} aria-disabled={saving}>{saving ? 'Saving…' : 'Save profile'}</button><button type="button" className="button" onClick={onCancel}>Cancel</button>{!keyless && <span className="subtle keychain-note">Keys are kept in your system keychain, never in the workspace or its backups.</span>}</div>
  </>
}

const PROVIDER_TIPS: Partial<Record<Provider, string>> = {
  claude_code: 'Uses the Claude plan your Claude Code is signed in to. No key is entered here, and the app never sees your password or token. To sign in, run claude once in a terminal.',
}

/** One select (Iris, 1.3 form): what the provider is sits behind the ? on its label. */
function ProviderPicker({ selected, choices, onChange }: { selected: Provider; choices: Provider[]; onChange: (provider: Provider) => void }) {
  return <Field label="Provider" tip={PROVIDER_TIPS[selected] ?? providers[selected].description}>{(id, describedBy) =>
    <select id={id} value={selected} aria-describedby={describedBy} onChange={event => onChange(event.target.value as Provider)}>
      {choices.map(provider => <option key={provider} value={provider}>{providers[provider].name}</option>)}
    </select>}</Field>
}

type KeyEntry = { saved: boolean; reused?: string; sharedWith: string[]; value: string; onChange: (value: string) => void; share: boolean; onShare: (value: boolean) => void }

function ConnectionFields({ config, patch, fresh, keyEntry, found, keyError }: { config: ProfileConfig; patch: Patch; fresh: boolean; keyEntry: KeyEntry; found?: string; keyError: string }) {
  const local = config.provider === 'local' || config.provider === 'kobold'
  if (config.provider === 'codex') return <CodexFields config={config} patch={patch} fresh={fresh} found={found} />
  if (config.provider === 'claude_code') return <ClaudeCodeFields config={config} patch={patch} fresh={fresh} found={found} />
  return <>
    {(local || config.provider === 'compatible') && <TextInput label="Server address" value={config.base_url} onChange={value => patch({ base_url: value })} maxLength={500} tip={local ? 'An address on this computer. LM Studio and Ollama usually end in /v1.' : 'The API base URL, without /models or /chat/completions.'} />}
    <TokenEntry key={config.provider} {...keyEntry} provider={config.provider} error={keyError} local={local || config.provider === 'compatible'} />
  </>
}

type CliFieldsProps = { config: ProfileConfig; patch: Patch; fresh: boolean; found?: string }

const CLI_FIELDS = {
  claude_code: { base: 'claude', name: 'Claude Code', hint: 'For a second Claude account: a folder of its own that keeps that account\'s sign-in. Test connection says how to sign in to it. Leave empty for the account Claude Code usually uses.' },
  codex: { base: 'codex', name: 'Codex', hint: 'For a second ChatGPT account: a folder of its own that keeps that account\'s sign-in. Test connection says how to sign in to it. Leave empty for the account Codex usually uses.' },
} as const

/** Which account and where the CLI is, for Claude Code and Codex. Folders show the home folder as ~ (expanded on save). */
function CliFields({ config, patch, fresh, found }: CliFieldsProps) {
  const provider = config.provider === 'codex' ? 'codex' : 'claude_code'
  const fields = CLI_FIELDS[provider]
  return <>
    <CliAccountPicker provider={provider} value={config.cli_account_dir} fresh={fresh} onPick={folder => patch({ cli_account_dir: folder })}>
      <TextInput label="Account folder (optional)" value={shownPath(config.cli_account_dir ?? '')} onChange={value => patch({ cli_account_dir: value })} maxLength={500} placeholder={folderExample(fields.base)} tip={fields.hint} />
    </CliAccountPicker>
    <TextInput label={`${fields.name} location (optional)`} value={config.cli_path ?? ''} onChange={value => patch({ cli_path: value })} maxLength={500} placeholder={found ? shownPath(found) : undefined} tip={`Leave empty to use the ${fields.name} found on this computer.`} />
  </>
}

function ClaudeCodeFields(props: CliFieldsProps) {
  return <>
    <Notice>Claude follows Anthropic’s usage policy, so it won’t write the adult side of life. Use it for everyday chat and the other non-explicit jobs, and give adult scenes a different profile.</Notice>
    <CliFields {...props} />
  </>
}

function CodexFields(props: CliFieldsProps) {
  return <>
    <p className="subtle">Uses the Codex CLI’s own login; no key is entered here. Codex runs in an empty temporary folder with its shell, plugins, web search and tools turned off.</p>
    <CliFields {...props} />
  </>
}

function ModelDiscovery({ config, discovery, onTest }: { config: ProfileConfig; discovery: Discovered; onTest: () => void }) {
  return <section className="model-discovery form-stack" aria-label="Connection">
    <TestButton blocked={config.provider === 'compatible' && !config.base_url.trim()} busy={discovery.busy} connected={connectedLine(discovery)} onTest={onTest} />
    {discovery.error && <Notice tone="error">{discovery.error}</Notice>}
    {discovery.result?.note && !discovery.result.models.length && <p className="subtle">{discovery.result.note}</p>}
  </section>
}

function connectedLine({ result }: Discovered) {
  if (!result) return ''
  return result.models.length ? `Connected, ${result.models.length} ${result.models.length === 1 ? 'model' : 'models'}` : 'Connected'
}

function TestButton({ blocked, busy, connected, onTest }: { blocked: boolean; busy: boolean; connected: string; onTest: () => void }) {
  return <div className="form-actions"><button type="button" className="button" disabled={busy || blocked} onClick={onTest}><PlugZap size={16} aria-hidden="true" />{busy ? 'Testing…' : 'Test connection'}</button>{connected && <span className="connection-success" role="status"><Check size={15} aria-hidden="true" />{connected}</span>}</div>
}

/** One box for the model: search what the service listed, or type the ID it uses. */
function ModelField({ config, patch, discovery }: { config: ProfileConfig; patch: Patch; discovery: Discovered }) {
  const models = discovery.result?.model_details ?? []
  const cost = costLine(config, models)
  return <div>
    <ModelCombobox label="Model" models={models} value={config.model} recommended={recommendedModel(config.provider, models)?.id} onChange={id => patch(typedModelSettings(id, config, models))}
      placeholder={models.length ? 'Search, or type an ID' : 'Test the connection, or type an ID'}
      tip="The exact name the service uses for the model, such as gpt-4o-mini or llama3.1:8b. Test connection lists the models this service offers, and picking one fills in its settings." />
    {config.model && cost && <p className="subtle model-cost">{cost}</p>}
  </div>
}

function MoreSettings({ config, patch, discovery }: { config: ProfileConfig; patch: Patch; discovery: Discovered }) {
  const model = discovery.result?.model_details?.find(item => item.id === config.model)
  return <div className="row-list"><FoldRow summary="More settings" value={<GenerationValue config={config} />}>
    <div className="fold-pad"><GenerationSettings config={config} patch={patch} model={model} /></div>
  </FoldRow></div>
}

function EmbeddingFields({ config, patch, discovery }: { config: ProfileConfig; patch: Patch; discovery: Discovered }) {
  return <ModelCombobox label="Embedding model" models={discovery.result?.model_details ?? []} value={config.embedding_model ?? ''} onChange={id => patch({ embedding_model: id })}
    placeholder="Search, or type an ID"
    tip="Turns memories into embeddings so recall finds related ones even when the words differ. EmbeddingGemma 2, Qwen3 Embedding 0.6B or nomic-embed-text work well." />
}

type KeyFieldProps = KeyEntry & { local: boolean; provider: Provider; error: string }

/** Where a profile's key comes from, and what the button beside it does. */
function keyRow({ saved, reused, sharedWith }: KeyEntry): [value: string, action: string] {
  if (saved) return [sharedWith.length ? `Shared with ${sharedWith.join(', ')}` : 'Saved', 'Replace key']
  // A key another profile saved for this service is used as it is; typing one is only for a different key.
  return reused ? [`From ${reused}`, 'Use a different key'] : ['None saved', 'Add API key']
}

function TokenEntry(entry: KeyFieldProps) {
  const [editing, setEditing] = useState(false)
  const missing = !entry.local && !entry.saved && !entry.reused
  // A hosted service without a key needs one first, so its box is open; a refused key opens it to be typed again.
  if (editing || missing || entry.error || entry.value) return <KeyField {...entry} onDone={() => setEditing(false)} />
  const [value, action] = keyRow(entry)
  return <div className="row-list key-row"><SettingRow label="API key" tip={entry.local ? 'Local servers can leave this empty, and an environment variable such as OPENAI_API_KEY also works.' : undefined}>
    {id => <><span className="row-value">{value}</span><button id={id} type="button" className="button" onClick={() => setEditing(true)}>{action}</button></>}
  </SettingRow></div>
}

function KeyField({ provider, error, local, saved, reused, sharedWith, value, onChange, share, onShare, onDone }: KeyFieldProps & { onDone: () => void }) {
  const others = sharedWith.join(', ')
  const back = reused && !saved ? `Use the ${reused} key` : saved ? 'Keep the saved key' : local ? 'Cancel key entry' : ''
  return <div className="token-entry"><KeyInput provider={provider} value={value} onChange={onChange} error={error} tip="Saved in your system keychain. It is never shown again." />
    {/* A replaced key does every job that shared it, so a rotated key keeps recall working; unticked, only this profile changes. */}
    {saved && others && <label className="checkbox-row"><input type="checkbox" checked={share} onChange={(event) => onShare(event.target.checked)} />Also use it for {others}</label>}
    {back && <button type="button" className="text-button" onClick={() => { onChange(''); onShare(true); onDone() }}>{back}</button>}</div>
}

/** "16K context · 800 reply", or "16K · 800" on a phone (Iris), with the full line as its title. */
function GenerationValue({ config }: { config: ProfileConfig }) {
  const full = generationSummary(config)
  return <span title={full}><span className="wide-only">{full}</span><span className="narrow-only" aria-label={full}>{generationShort(config)}</span></span>
}
