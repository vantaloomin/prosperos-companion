// Applying a connection test's model list, adapted from prosperos-study src/features/models/discovery.ts at bbcbde4.
import { recommendedModel } from './recommended.ts'
import { cliProviders, embeddingProviders, initialConfig, providers, type ModelProfile, type ProfileConfig, type Provider } from './types.ts'

export interface DiscoveredModel { id: string; name: string; context_tokens: number | null; max_output_tokens: number | null; limit_source: 'provider' | 'unreported'; supported_parameters?: string[]; supported_efforts?: string[]; price?: [number, number] }
export interface Discovery { available: boolean; models: string[]; model_details?: DiscoveredModel[]; generated: false; note?: string; location?: string }

/** A newly chosen model starts at the usual context size and the same model keeps the size it has, never above the
 * limit the service reports: a model's full limit costs more and reserves memory on local servers. The longest reply never rises above what the model reports. Effort levels the
 * service does not list stay as the app learned them from the model (companion/providers/efforts.py). */
export function discoveredSettings(model: DiscoveredModel, current: ProfileConfig): Partial<ProfileConfig> {
  return {
    model: model.id,
    reported_capabilities: { model_id: model.id, context_tokens: model.context_tokens, max_output_tokens: model.max_output_tokens, supported_parameters: model.supported_parameters ?? null, supported_efforts: model.supported_efforts ?? learnedEfforts(model.id, current) },
    context_tokens: model.context_tokens ? Math.max(1024, Math.min(model.context_tokens, contextStart(model.id, current))) : contextStart(model.id, current),
    max_output_tokens: model.max_output_tokens ? Math.max(64, Math.min(current.max_output_tokens, model.max_output_tokens)) : current.max_output_tokens,
  }
}

const contextStart = (id: string, current: ProfileConfig) => id === current.model ? current.context_tokens : initialConfig.context_tokens

function learnedEfforts(id: string, current: ProfileConfig): string[] | null {
  const reported = current.reported_capabilities
  return reported?.model_id === id ? reported.supported_efforts ?? null : null
}

/** A typed ID uses a listed model's limits when it matches one, and otherwise forgets reported limits. */
export function typedModelSettings(id: string, current: ProfileConfig, models: DiscoveredModel[] = []): Partial<ProfileConfig> {
  const known = models.find(model => model.id === id)
  return known ? discoveredSettings(known, current) : {
    model: id, context_tokens: contextStart(id, current),
    ...(id === current.model ? {} : { reported_capabilities: null }),
  }
}

/** After a test, keep the chosen model; with none chosen the app picks one: the only one returned, or the one it
 * recommends. */
export function applyDiscovered(result: Discovery, config: ProfileConfig): ProfileConfig {
  const models = result.model_details ?? []
  const start = models.length === 1 ? models[0] : recommendedModel(config.provider, models)
  const selected = models.find(model => model.id === config.model) ?? (config.model ? undefined : start)
  return selected ? { ...config, ...discoveredSettings(selected, config) } : config
}

export function filterModels(models: DiscoveredModel[], query: string) {
  const words = query.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean)
  return models.filter(model => words.every(word => `${model.name} ${model.id}`.toLocaleLowerCase().includes(word)))
}

/** The model box's list: what matches the search, the recommended one first, and last the typed ID itself when the
 * service did not list it. */
export function pickerOptions(models: DiscoveredModel[], query: string, recommended?: string): { id: string; name: string; typed?: boolean }[] {
  if (!models.length) return []
  const found: { id: string; name: string; typed?: boolean }[] = filterModels(models, query).sort((a, b) => Number(b.id === recommended) - Number(a.id === recommended))
  return query && !models.some(model => model.id === query) ? [...found, { id: query, name: query, typed: true }] : found
}

export const profileReady = (config: ProfileConfig) => config.purpose !== 'recall' && !!config.model.trim() && (cliProviders.includes(config.provider) || !!config.base_url.trim())
/** A recall profile with an embedding model can do recall, and only recall. */
export const recallReady = (config: ProfileConfig) => config.purpose === 'recall' && !!config.embedding_model?.trim() && embeddingProviders.includes(config.provider) && !!config.base_url.trim()

/** A key typed for one provider and address is never kept for another. */
export function savedKeyApplies(initial: ProfileConfig | undefined, hasSavedKey: boolean, config: ProfileConfig) {
  return !!initial && hasSavedKey && initial.provider === config.provider && (!initial.base_url || initial.base_url === config.base_url)
}

const address = (config: ProfileConfig) => (config.base_url || '').replace(/\/+$/, '')

/** The profile whose saved key a new or keyless profile on the same provider and address uses (the server reuses it on
 * save, most recently changed first), so one key does every job. */
export function reusableKey(profiles: ModelProfile[], config: ProfileConfig, excluding?: string) {
  if (cliProviders.includes(config.provider)) return undefined
  return profiles.filter(other => other.id !== excluding && other.has_saved_key && other.config.provider === config.provider && address(other.config) === address(config))
    .sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? ''))[0]
}

/** The text profile whose saved key an image API on `provider` borrows when it has none of its own
 * (companion/images/backends.py text_profile_key): the same provider at its usual address. */
export function imageKeyFrom(profiles: ModelProfile[], provider: string, baseUrl: string) {
  const text = (provider === 'other' ? 'compatible' : provider) as Provider
  const wanted = (provider === 'other' ? baseUrl : providers[text]?.url ?? '').replace(/\/+$/, '')
  if (!wanted) return undefined
  return profiles.filter(profile => profile.has_saved_key && profile.config.provider === text && address(profile.config) === wanted)
    .sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? ''))[0]
}
