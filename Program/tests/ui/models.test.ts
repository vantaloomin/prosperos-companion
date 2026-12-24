import assert from 'node:assert/strict'
import { test } from 'node:test'
import { applyDiscovered, discoveredSettings, filterModels, profileReady, recallReady, savedKeyApplies, typedModelSettings, type DiscoveredModel } from '../../src/features/settings/models/discovery.ts'
import { jobChoice } from '../../src/features/settings/models/routing.ts'
import { configFor, recallConfigFor, type ModelsOverview } from '../../src/features/settings/models/types.ts'

const sonnet: DiscoveredModel = { id: 'anthropic/claude-sonnet-5.6', name: 'Claude Sonnet 5.6', context_tokens: 200000, max_output_tokens: 500, limit_source: 'provider', supported_efforts: ['low', 'high'] }
const mystery: DiscoveredModel = { id: 'mystery', name: 'mystery', context_tokens: null, max_output_tokens: null, limit_source: 'unreported' }

test('a chosen model starts at 32K and never raises the reply above its reported limit', () => {
  const settings = discoveredSettings(sonnet, configFor('openrouter'))
  assert.equal(settings.context_tokens, 32000)
  assert.equal(settings.max_output_tokens, 500)
  assert.deepEqual(settings.reported_capabilities?.supported_efforts, ['low', 'high'])
})

test('testing again keeps the effort levels the app learned from the model, unless the service lists its own', () => {
  const learned = { ...configFor('openai'), model: 'mystery', reported_capabilities: { model_id: 'mystery', context_tokens: null, max_output_tokens: null, supported_parameters: null, supported_efforts: ['none', 'low'] } }
  assert.deepEqual(discoveredSettings(mystery, learned).reported_capabilities?.supported_efforts, ['none', 'low'])
  assert.equal(discoveredSettings({ ...mystery, id: 'other' }, learned).reported_capabilities?.supported_efforts, null)
  assert.deepEqual(discoveredSettings({ ...mystery, supported_efforts: ['high'] }, learned).reported_capabilities?.supported_efforts, ['high'])
})

test('a typed ID forgets reported limits unless it matches a listed model', () => {
  const current = { ...configFor('openrouter'), ...discoveredSettings(sonnet, configFor('openrouter')) }
  assert.equal(typedModelSettings('other', current, [sonnet]).reported_capabilities, null)
  assert.equal(typedModelSettings(sonnet.id, current, [sonnet]).context_tokens, 32000)
})

test('a chosen model starts at its own limit when that is smaller than 32K', () => {
  assert.equal(discoveredSettings({ ...sonnet, context_tokens: 8192 }, configFor('local')).context_tokens, 8192)
  assert.equal(discoveredSettings(mystery, { ...configFor('local'), model: 'other', context_tokens: 200000 }).context_tokens, 32000)
})

test('testing again keeps the chosen context size, unless the service now reports less', () => {
  const again = (context_tokens: number, reported = 200000) => applyDiscovered({ available: true, models: [], model_details: [{ ...sonnet, context_tokens: reported }], generated: false }, { ...configFor('openrouter'), model: sonnet.id, context_tokens }).context_tokens
  assert.equal(again(128000), 128000)
  assert.equal(again(16000), 16000)
  assert.equal(again(200000), 200000)
  assert.equal(again(128000, 64000), 64000)
})

test('a test picks the only returned model, and otherwise keeps the choice', () => {
  assert.equal(applyDiscovered({ available: true, models: [], model_details: [mystery], generated: false }, configFor('local')).model, 'mystery')
  assert.equal(applyDiscovered({ available: true, models: [], model_details: [mystery, sonnet], generated: false }, configFor('compatible')).model, '')
  const plan = (id: string): DiscoveredModel => ({ id, name: id, context_tokens: null, max_output_tokens: null, limit_source: 'unreported' })
  assert.equal(applyDiscovered({ available: true, models: [], model_details: [plan('opus'), plan('sonnet')], generated: false }, configFor('claude_code')).model, 'sonnet')
})

test('model search matches every word in the name or ID', () => {
  assert.deepEqual(filterModels([sonnet, mystery], 'claude 5.6').map(model => model.id), [sonnet.id])
})

test('readiness and saved keys follow provider and address', () => {
  assert.equal(profileReady(configFor('codex')), false)
  assert.equal(profileReady({ ...configFor('codex'), model: 'gpt-5' }), true)
  assert.equal(profileReady({ ...configFor('claude_code'), model: 'sonnet' }), true)
  const saved = { ...configFor('compatible'), base_url: 'https://one.example/v1' }
  assert.equal(savedKeyApplies(saved, true, { ...saved, model: 'x' }), true)
  assert.equal(savedKeyApplies(saved, true, { ...saved, base_url: 'https://two.example/v1' }), false)
  assert.equal(savedKeyApplies(saved, true, configFor('openai')), false)
})

test('a job without its own profile shows the conversation profile it uses', () => {
  const profile = (id: string, name: string) => ({ id, name, revision: 1, config: configFor('local'), provider_name: 'Local', has_saved_key: false, ready: true })
  const overview: ModelsOverview = { profiles: [profile('a', 'Local'), profile('b', 'Claude')], routes: { chat: 'a', drafting: 'b' }, jobs: [] }
  assert.deepEqual(jobChoice(overview, 'life'), { value: '', inherited: 'Local' })
  assert.deepEqual(jobChoice(overview, 'drafting'), { value: 'b', inherited: null })
  assert.deepEqual(jobChoice(overview, 'chat'), { value: 'a', inherited: null })
})

test('recall profiles are apart from text profiles', () => {
  const recall = { ...recallConfigFor('local'), embedding_model: 'qwen3-embedding' }
  assert.equal(recallReady(recall), true)
  assert.equal(profileReady({ ...recall, model: 'chat' }), false)
  assert.equal(recallReady({ ...configFor('local'), embedding_model: 'qwen3-embedding' }), false)
  assert.equal(recallReady({ ...recallConfigFor('anthropic'), embedding_model: 'x' }), false)
})

test('the app starts each service on its newest everyday model', async () => {
  const { costLine, recommendedModel } = await import('../../src/features/settings/models/recommended.ts')
  const { pickerOptions } = await import('../../src/features/settings/models/discovery.ts')
  const listed = (...ids: string[]) => ids.map((id) => ({ id, name: id, context_tokens: null, max_output_tokens: null, limit_source: 'unreported' as const }))
  const claude = listed('claude-opus-5-6', 'claude-sonnet-4-6', 'claude-sonnet-5-6', 'claude-sonnet-4-20250514')
  assert.equal(recommendedModel('anthropic', claude)?.id, 'claude-sonnet-5-6')
  assert.equal(recommendedModel('openrouter', listed('anthropic/claude-sonnet-5', 'anthropic/claude-sonnet-5.6', 'anthropic/claude-sonnet-5.6:beta'))?.id, 'anthropic/claude-sonnet-5.6')
  assert.equal(recommendedModel('local', listed('text-embedding-nomic', 'qwen3.5-9b'))?.id, 'qwen3.5-9b')
  assert.equal(recommendedModel('compatible', claude), undefined)
  assert.equal(applyDiscovered({ available: true, models: [], model_details: claude, generated: false }, configFor('anthropic')).model, 'claude-sonnet-5-6')
  assert.equal(costLine({ provider: 'anthropic', model: 'claude-sonnet-5-6' }), 'About 1¢ a reply')
  assert.equal(costLine({ provider: 'anthropic', model: 'claude-sonnet-9' }), '')
  assert.equal(costLine({ provider: 'openrouter', model: 'x' }, [{ ...listed('x')[0], price: [10, 50] }]), 'About 4¢ a reply')
  assert.equal(pickerOptions(claude, '', 'claude-sonnet-5-6')[0].id, 'claude-sonnet-5-6')
  assert.deepEqual(pickerOptions(claude, 'my-model'), [{ id: 'my-model', name: 'my-model', typed: true }])
})

test('the first run turns three answers into one connection', async () => {
  const { answersConfig, chosenName, startingWriter } = await import('../../src/features/setup/setupText.ts')
  const answers = { writer: 'claude' as const, plan: false, planFolder: '', service: 'openrouter' as const, app: 'ollama' as const, address: '' }
  assert.equal(answersConfig(answers).provider, 'anthropic')
  assert.equal(answersConfig({ ...answers, plan: true, planFolder: '~/.claude2' }).cli_account_dir, '~/.claude2')
  assert.equal(answersConfig({ ...answers, writer: 'service' }).provider, 'openrouter')
  assert.equal(answersConfig({ ...answers, writer: 'computer' }).base_url, 'http://127.0.0.1:11434/v1')
  assert.equal(startingWriter({ pick: { fits: true } } as never), 'computer')
  assert.equal(startingWriter(undefined), 'claude')
  assert.equal(chosenName('sonnet', []), 'Claude Sonnet')
})
