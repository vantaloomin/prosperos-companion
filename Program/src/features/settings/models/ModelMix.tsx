import { api } from '../../../api'
import { SettingRow, SwitchRow } from '../../../components/Rows'
import { isRecall, type ModelsOverview, type ModelMix as Mix } from './types'

const OFF: Mix = { enabled: false, mode: 'random', profile_ids: [] }

/** The Conversation profile and one other: a mix that works the moment it is turned on. */
function starter(chat: string | undefined, ids: string[]) {
  return [...(chat && ids.includes(chat) ? [chat] : []), ...ids.filter(id => id !== chat)].slice(0, 2)
}

/** Mix models in chat (like a rotation): each reply comes from one of the chosen profiles, at random or in turn, with
 * that profile's own model and settings. Off by default; with fewer than two finished profiles the Conversation
 * profile answers. */
export function ModelMix({ overview, onChanged, onError }: { overview: ModelsOverview; onChanged: (data?: ModelsOverview) => void; onError: (text: string) => void }) {
  const mix = overview.mix?.chat ?? OFF
  const ready = overview.profiles.filter(profile => profile.ready && !isRecall(profile.config))
  if (ready.length < 2) return null
  const save = async (change: Partial<Mix>) => {
    const next = { ...mix, ...change }
    // Turning it on with nothing picked starts from the Conversation profile and the newest other one.
    if (next.enabled && !next.profile_ids.length) next.profile_ids = starter(overview.routes.chat, ready.map(profile => profile.id))
    try { onChanged(await api<ModelsOverview>('/models/mix', { job: 'chat', ...next }, 'PUT')) } catch (error) { onError(error instanceof Error ? error.message : 'Not changed.') }
  }
  const toggle = (id: string, on: boolean) => void save({ profile_ids: on ? [...mix.profile_ids, id] : mix.profile_ids.filter(item => item !== id) })
  const safeOnly = ready.filter(profile => mix.profile_ids.includes(profile.id) && profile.config.provider === 'claude_code')
  return <SwitchRow nested label="Mix models in chat" checked={mix.enabled} onChange={value => void save({ enabled: value })}
    tip="Each reply comes from one of the models you pick, with its own settings, for more variety. Other jobs keep their own model.">
    {mix.enabled && <>
      {ready.map(profile => <SwitchRow key={profile.id} nested label={profile.name} checked={mix.profile_ids.includes(profile.id)} onChange={on => toggle(profile.id, on)} />)}
      <SettingRow nested label="Order" tip="At random can repeat a model. In turn goes through them one after another.">{id => <select id={id} value={mix.mode} onChange={event => void save({ mode: event.target.value as Mix['mode'] })}>
        <option value="random">At random</option><option value="in_turn">In turn</option>
      </select>}</SettingRow>
      {mix.profile_ids.length < 2 && <p className="setting-row nested row-note">Pick at least two. Until then the conversation model answers.</p>}
      {safeOnly.length > 0 && <p className="setting-row nested row-note">{safeOnly.map(profile => profile.name).join(', ')} won’t write the adult side of life, so those replies stay non-explicit.</p>}
    </>}
  </SwitchRow>
}
