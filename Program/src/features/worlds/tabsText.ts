import type { World, Worlds } from '../../types'

/** Two worlds open at once (companion/tabs.py): the words for the user's main tab and their other tab (Iris,
 * companion-design/v160-two-worlds-direction.md). "Tab", never "window": it opens a browser tab. */

type Tabs = Worlds['tabs']

/** The quiet button beside "Go there", in the main tab only: a new tab while only one is open, the other tab once
 * both are (it moves there, so the label says what will happen). The other tab has "Go there" alone, which moves
 * that tab itself (Iris, pr680-two-tabs-review.md). */
export function openLabel(tabs: Tabs): string | null {
  if (tabs?.other) return null
  return tabs?.address ? 'Open in your other tab' : 'Open in a new tab'
}

/** The two tabs keep one name each wherever they are read: seen from the other tab, the tab a world is open in is
 * "your main tab". */
function thatTab(tabs: Tabs): string {
  return tabs?.other ? 'your main tab' : 'your other tab'
}

/** After a world's companions in the list, when it is open in the user's other tab (or, seen from there, the main one). */
export function elsewhereTag(world: Pick<World, 'elsewhere'>, tabs: Tabs): string {
  return world.elsewhere ? ` · In ${thatTab(tabs)}` : ''
}

/** In place of "Last here…" for a world that is open in that tab. */
export function elsewhereLine(tabs: Tabs): string {
  return `Open in ${thatTab(tabs)}`
}

export const SHOW_LABEL = 'Show that tab'

/** The note the other tab shows once in the chat when the main tab moved it to another world. */
export function movedLine(world: string): string {
  return `Now in ${world}, opened from your main tab.`
}

/** The top of Settings in the other tab. */
export const SETTINGS_LINE = 'Settings follow your main tab, so change them there. Models, pictures, voices and updates are only there.'

export const RESTING_LINE = "This tab's world is resting. Open it again from Worlds in your main tab."
export const MAIN_LINK = 'Go to your main tab'

/** The resting page's heading, for a screen reader to land on; it is not shown. */
export function restingTitle(world: string | null): string {
  return `${world || 'This world'} is resting`
}

/** When the browser would not open or show the tab: the way there as a plain link. */
export function blockedLine(world: string): string {
  return `Your browser kept the tab from opening. ${world} is ready.`
}

/** The address a tab is sent to: the chat, with the world to name once when the tab was moved there (`moved`). */
export function tabAddress(address: string, moved?: string): string {
  return `${address}${moved ? `?arrived=${encodeURIComponent(moved)}` : ''}#conversation`
}

/** The world a moved tab arrived in, read back from an address made by `tabAddress`; null for any other. */
export function arrivedIn(search: string): string | null {
  return new URLSearchParams(search).get('arrived')?.trim().slice(0, 80) || null
}
