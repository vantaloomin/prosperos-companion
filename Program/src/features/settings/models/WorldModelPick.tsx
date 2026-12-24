import { api } from '../../../api'
import { SettingRow } from '../../../components/Rows'
import { useWorlds } from '../../worlds/useWorlds'
import type { ModelsOverview } from './types'

/** Whether this world has job assignments of its own (companion/world_models.py), such as a different chat model in
 * one world. Every world uses the usual ones until the user says otherwise; shown once there is another world. */
export function WorldModelPick({ overview, onChanged, onError }: { overview: ModelsOverview; onChanged: (data?: ModelsOverview) => void; onError: (text: string) => void }) {
  const worlds = useWorlds()
  const count = worlds.data?.personas.reduce((total, persona) => total + persona.worlds.length, 0) ?? 0
  const own = !!overview.world?.own
  const name = worlds.data?.world.name
  if (!name || (count < 2 && !own)) return null
  const change = async (value: boolean) => {
    try { onChanged(await api<ModelsOverview>('/models/world', { own: value }, 'PUT')) } catch (error) { onError(error instanceof Error ? error.message : 'Not changed.') }
  }
  return <SettingRow label={`Models in ${name}`} tip={`This world's own starts from the usual ones and changes only ${name}. Mix models in chat works only with the usual ones.`}>{(id) => (
    <select id={id} value={own ? 'own' : 'usual'} onChange={(event) => void change(event.target.value === 'own')}>
      <option value="usual">Same as your other worlds</option>
      <option value="own">This world's own</option>
    </select>
  )}</SettingRow>
}
