/** Wording for What you eat on the Persona page (companion/life/your_food.py). */
import type { FoodShown } from '../../types'
import { DIET_LABELS } from '../character/kitchenText.ts'

/** What the pickers offer before the persona is saved. */
export const NEW_FOOD: FoodShown = {
  found: { diet: '', avoids: [], source: '' },
  diets: ['omnivore', 'pescatarian', 'vegetarian', 'vegan', 'carnivore'],
  avoid_choices: ['nuts', 'shellfish', 'dairy', 'gluten', 'pork'],
}

/** The diet picker's first option, the app's own reading: "As About you says (Vegan)", "As you said in chat
 * (Vegan)", or "Not said". */
export function foundDiet(found: FoodShown['found']): string {
  if (!found.diet) return 'Not said'
  const label = DIET_LABELS[found.diet] ?? found.diet
  return found.source === 'chat' ? `As you said in chat (${label})` : `As About you says (${label})`
}
