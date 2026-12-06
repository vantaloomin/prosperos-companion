import { useQuery } from '@tanstack/react-query'
import { api } from '../../api'
import type { Worlds } from '../../types'
import { useOtherTab } from './useOtherTab'
import { WORLDS_KEY } from './useWorlds'

const CHECK_MS = 10_000

/**
 * The user's other tab is served by a second copy of the app, which stops when it has had no page for a while or
 * when the app's main copy closes (companion/tabs.py). A page still open then says its world is resting rather than
 * failing one request at a time. `main` is where the main tab is and `world` this tab's world, as last heard (a failed check keeps the last answer).
 */
export function useResting(): { resting: boolean; main: string | null; world: string | null } {
  const otherTab = useOtherTab()
  const worlds = useQuery({ queryKey: WORLDS_KEY, queryFn: () => api<Worlds>('/worlds'), enabled: otherTab })
  const alive = useQuery({ queryKey: ['other-tab-alive'], queryFn: () => api<{ status: string }>('/health'), enabled: otherTab,
    refetchInterval: CHECK_MS, retry: 1, retryDelay: 2000, staleTime: 0, gcTime: 0 })
  return { resting: otherTab && alive.isError, main: worlds.data?.tabs?.address ?? null, world: worlds.data?.world.name ?? null }
}
