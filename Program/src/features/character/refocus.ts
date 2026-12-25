import type { QueryClient } from '@tanstack/react-query'
import { COMPANION_KEY } from '../../companion'
import type { Companion } from '../../types'
import { PHONE_STATUS_KEY } from '../phone/phoneAccess'

// Not reset: whether this device may open the app (resetting it unmounts the whole app while it is
// asked again, so the view falls back to the old address), a switch page's own draft, and the chat list (it
// covers every companion, so it stays on screen while the switch happens). Matchlight stays on screen too while a match
// becomes a companion, rather than opening again under the button just pressed.
const KEPT = new Set([PHONE_STATUS_KEY[0], 'cast-draft', 'chats', 'dating'])

/** After another companion's chat opens, or one starts over, every view reloads for the one now in focus. Given the new
 * `companion`, the page the user is on stays up meanwhile, so its button can go on saying it is working. */
export async function refocus(client: QueryClient, companion?: Companion) {
  if (companion) client.setQueryData(COMPANION_KEY, companion)
  const kept = (key: string) => KEPT.has(key) || (companion !== undefined && key === COMPANION_KEY[0])
  await client.resetQueries({ predicate: (query) => !kept(String(query.queryKey[0])) })
  void client.invalidateQueries({ queryKey: ['dating'] })
  await client.invalidateQueries({ queryKey: ['chats'] })
}
