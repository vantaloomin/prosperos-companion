import type { World } from '../../types'

/** Where the user lives, as the form holds it: a blank neighbourhood is the app's to pick. */
export interface HomeDraft { city_id: string; neighbourhood: string }

export function homeDraft(world: World): HomeDraft {
  return { city_id: world.home?.city_id ?? world.city_id, neighbourhood: world.home?.neighbourhood ?? '' }
}
