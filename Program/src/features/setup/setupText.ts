// The first run's words and choices (Iris, companion-design/v171-first-run-models-direction.md).
import type { ReadyView } from '../ready/readyText'
import { modelTitle } from '../settings/models/recommended.ts'
import { configFor, type ProfileConfig, type Provider } from '../settings/models/types.ts'
import type { DiscoveredModel } from '../settings/models/discovery'

export type Writer = 'claude' | 'service' | 'computer'
export const WRITERS: { id: Writer; label: string }[] = [
  { id: 'claude', label: 'Claude' }, { id: 'service', label: 'Another service' }, { id: 'computer', label: 'On this computer' },
]

export const SERVICES: Provider[] = ['openrouter', 'openai', 'google', 'nanogpt', 'codex', 'compatible']

export type LocalApp = 'lmstudio' | 'ollama' | 'kobold'
export const LOCAL_APPS: Record<LocalApp, { label: string; provider: Provider; address: string }> = {
  lmstudio: { label: 'LM Studio', provider: 'local', address: 'http://127.0.0.1:1234/v1' },
  ollama: { label: 'Ollama', provider: 'local', address: 'http://127.0.0.1:11434/v1' },
  kobold: { label: 'KoboldCpp', provider: 'kobold', address: 'http://127.0.0.1:5001/api/v1' },
}

/** The app decides, the user can change it: a model of their own when the graphics card fits one, else Claude. */
export const startingWriter = (ready: Pick<ReadyView, 'pick'> | undefined): Writer => ready?.pick.fits ? 'computer' : 'claude'

export interface Answers { writer: Writer; plan: boolean; planFolder: string; service: Provider; app: LocalApp; address: string }

/** The profile the answers make, before a model is picked. */
export function answersConfig(answers: Answers): ProfileConfig {
  if (answers.writer === 'claude') return answers.plan ? { ...configFor('claude_code'), cli_account_dir: answers.planFolder } : configFor('anthropic')
  if (answers.writer === 'service') return { ...configFor(answers.service), ...(answers.service === 'compatible' ? { base_url: answers.address.trim() } : {}) }
  const app = LOCAL_APPS[answers.app]
  return { ...configFor(app.provider), base_url: answers.address.trim() || app.address }
}

const PLAIN: Partial<Record<string, string>> = { sonnet: 'Claude Sonnet', opus: 'Claude Opus', haiku: 'Claude Haiku', fable: 'Claude Fable' }

/** The model as the user knows it, also the new profile's name. */
export function chosenName(model: string, models: DiscoveredModel[]): string {
  const listed = models.find((item) => item.id === model)
  return (PLAIN[model] ?? (listed ? modelTitle(listed) : model)).slice(0, 120)
}
