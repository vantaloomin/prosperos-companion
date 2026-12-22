import type { Persona } from '../../types'
import { Field, Toggle } from '../../components/Fields'
import { AVOID_LABELS, DIET_LABELS } from '../character/kitchenText'
import { NEW_FOOD, foundDiet } from './personaFoodText'

interface Props { persona?: Persona; diet: string; avoids: string[] | null; onChange: (change: { diet?: string; avoids?: string[] }) => void }

/** What the user eats, read from their own words until they pick: companions cook, order and offer them only that. */
export function PersonaFood({ persona, diet, avoids, onChange }: Props) {
  const shown = persona?.food_shown ?? NEW_FOOD
  const ticked = avoids ?? shown.found.avoids
  const flip = (name: string, on: boolean) => onChange({ avoids: shown.avoid_choices.filter((item) => item === name ? on : ticked.includes(item)) })
  return (
    <div className="persona-food">
      <Field label="What you eat" tip="Companions cook, order and offer you only what you can eat.">{(id, describedBy) => (
        <select id={id} aria-describedby={describedBy} value={diet} onChange={(event) => onChange({ diet: event.target.value })}>
          <option value="">{foundDiet(shown.found)}</option>
          {shown.diets.map((item) => <option key={item} value={item}>{DIET_LABELS[item] ?? item}</option>)}
        </select>
      )}</Field>
      <fieldset className="persona-avoids">
        <legend>You avoid</legend>
        {shown.avoid_choices.map((item) => (
          <Toggle key={item} label={AVOID_LABELS[item] ?? item} checked={ticked.includes(item)} onChange={(on) => flip(item, on)} />
        ))}
      </fieldset>
    </div>
  )
}
