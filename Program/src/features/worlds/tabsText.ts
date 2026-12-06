import type { World, Worlds } from '../../types'

/** Two worlds open at once (companion/tabs.py): the words for the user's main tab and their other tab (Iris,
 * companion-design/v160-two-worlds-direction.md). "Tab", never "window": it opens a browser tab. */

type Tabs = Worlds['tabs']

/** The quiet button beside "Go there": a new tab while only one is open, the other tab once both are (it moves
 * there, so the label says what will happen). Null where it isn't offered: the other tab while the app's main copy
 * is gone, which alone starts a second one. */
export function openLabel(tabs: Tabs): string | null {
  if (tabs?.address) return 'Open in your other tab'
  return tabs?.other ? null : 'Open in a new tab'
}

/** After a world's companions in the list, when it is open in the user's other tab. */
export function elsewhereTag(world: Pick<World, 'elsewhere'>): string {
  return world.elsewhere ? ' · In your other tab' : ''
}

/** In place of "Last here…" for a world that is open in the other tab. */
export const ELSEWHERE_LINE = 'Open in your other tab'
export const SHOW_LABEL = 'Show that tab'

/** The line the other tab shows once when it was moved to another world from the tab the user pressed in. */
export function movedLine(world: string, fromOther: boolean): string {
  return `Now in ${world}. You opened it here from your ${fromOther ? 'other' : 'main'} tab.`
}

/** The top of Settings in the other tab. */
export const SETTINGS_LINE = 'Models, pictures, voices and updates are set in your main tab.'

export const RESTING_LINE = "This tab's world is resting. Open it again from Worlds in your main tab."
export const MAIN_LINK = 'Go to your main tab'

/** When the browser would not open or show the tab: the way there as a plain link. */
export function blockedLine(world: string): string {
  return `Your browser kept the tab from opening. ${world} is ready.`
}

/** The address a tab is sent to: the chat, with the line to show once when it was moved (`arrival` on the way in). */
export function tabAddress(address: string, moved?: { world: string; fromOther: boolean }): string {
  const query = moved ? `?arrived=${encodeURIComponent(moved.world)}&from=${moved.fromOther ? 'other' : 'main'}` : ''
  return `${address}${query}#conversation`
}

/** The world and the tab it was opened from, read back from an address made by `tabAddress`; null for any other. */
export function arrivedFrom(search: string): { world: string; fromOther: boolean } | null {
  const params = new URLSearchParams(search)
  const world = params.get('arrived')?.trim()
  return world ? { world: world.slice(0, 80), fromOther: params.get('from') === 'other' } : null
}
