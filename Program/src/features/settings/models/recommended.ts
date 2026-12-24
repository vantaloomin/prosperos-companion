// Which model a service starts on, so nobody has to know one by name: the newest of a family that suits everyday
// chat, found in the list the service returns, so a new release is picked up without an app update.
import type { DiscoveredModel } from './discovery.ts'
import type { ProfileConfig, Provider } from './types.ts'

/** Dollars per million tokens in and out. */
export type Price = [number, number]
interface Family { name: string; pattern: RegExp; price?: Price }

// Prices looked up on 2026-12-24, for services that do not list them with their models. The first match wins.
const SONNET: Price = [2, 10]
const FAMILIES: Partial<Record<Provider, Family>> = {
  anthropic: { name: 'Claude Sonnet', pattern: /^claude-sonnet-(\d+)-(\d{1,2})$/, price: SONNET },
  openrouter: { name: 'Claude Sonnet', pattern: /^anthropic\/claude-sonnet-(\d+)(?:\.(\d+))?$/, price: SONNET },
  nanogpt: { name: 'Claude Sonnet', pattern: /^anthropic\/claude-sonnet-(\d+)(?:\.(\d+))?$/, price: SONNET },
  openai: { name: 'GPT Sol', pattern: /^gpt-(\d+)(?:\.(\d+))?-sol$/, price: [2, 10] },
  google: { name: 'Gemini Flash', pattern: /^gemini-(\d+)(?:\.(\d+))?-flash$/, price: [0.83, 4.13] },
  claude_code: { name: 'Claude Sonnet', pattern: /^sonnet$/ },
}
// What runs on this computer, or a plan's own list, is already the user's short list: the first that writes text.
const FIRST_LISTED: Provider[] = ['local', 'kobold', 'codex']

const version = (id: string, pattern: RegExp) => { const [, major = 0, minor = 0] = pattern.exec(id) ?? []; return Number(major) * 1000 + Number(minor) }

/** The model to start on, or undefined when the service lists nothing the app would pick by itself. */
export function recommendedModel(provider: Provider, models: DiscoveredModel[]): DiscoveredModel | undefined {
  if (FIRST_LISTED.includes(provider)) return models.find(model => !/embed/i.test(model.id))
  const family = FAMILIES[provider]
  if (!family) return undefined
  return models.filter(model => family.pattern.test(model.id)).sort((a, b) => version(b.id, family.pattern) - version(a.id, family.pattern))[0]
}

export const familyName = (provider: Provider) => FAMILIES[provider]?.name ?? ''

/** "Anthropic: Claude Sonnet 5.6" (OpenRouter's way) reads as "Claude Sonnet 5.6". */
export const modelTitle = (model: Pick<DiscoveredModel, 'id' | 'name'>) => model.name.replace(/^[^:/]{1,30}: /, '')

// 52 real requests on Claude Sonnet 5.6 ($2 in, $10 out) came to $0.45 on 2026-12-24.
const REPLY_COST = 0.45 / 52

/** "About 1¢ a reply", from the price the service lists, else the family's; '' when neither is known. */
export function costLine(config: Pick<ProfileConfig, 'provider' | 'model'>, models: DiscoveredModel[] = []): string {
  const family = FAMILIES[config.provider]
  const price = models.find(model => model.id === config.model)?.price ?? (family && (!config.model || family.pattern.test(config.model)) ? family.price : undefined)
  if (!price) return ''
  const cents = REPLY_COST * (price[0] / SONNET[0] + price[1] / SONNET[1]) / 2 * 100
  if (cents === 0) return 'Free'
  return cents < 0.75 ? 'Under 1¢ a reply' : `About ${Math.round(cents)}¢ a reply`
}

/** Where each service hands out keys. */
export const KEY_PAGES: Partial<Record<Provider, string>> = {
  anthropic: 'https://platform.claude.com/settings/keys',
  openai: 'https://platform.openai.com/api-keys',
  openrouter: 'https://openrouter.ai/settings/keys',
  google: 'https://aistudio.google.com/apikey',
  nanogpt: 'https://nano-gpt.com/api',
}
