import { useQuery } from '@tanstack/react-query'
import { api } from '../../api'
import type { ShareablePerson } from '../../types'

/** People the open companion could know too: in the other companions' circles (companion/life/shared_people.py), or met
 * (companion/life/known_people.py). */
export function useShareable(): ShareablePerson[] {
  return useQuery({ queryKey: ['circle', 'shareable'], queryFn: () => api<ShareablePerson[]>('/life/circle/shareable') }).data ?? []
}
