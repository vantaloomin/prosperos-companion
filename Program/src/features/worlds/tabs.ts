import { api } from '../../api'
import type { World, Worlds } from '../../types'
import { arrivedFrom, movedLine, tabAddress } from './tabsText'

/**
 * Two worlds open at once (companion/tabs.py): opening and showing the user's other browser tab, which a second
 * copy of the app serves at an address of its own. The tab is reached while the click still counts, so the browser
 * lets it open, and is sent to its address once the app says where that is.
 */

// The browser's name for the tab the main tab opens, so pressing again reaches the same tab rather than a third.
const OTHER_TAB = 'companion-other-tab'
const MAIN_TAB = 'companion-main-tab'
// How long a tab asked to come forward gets before the address is opened instead.
const FOCUS_MS = 400

/** The tab to open or show from here. From the other tab, the main tab is the one that opened it. */
function reach(fromOther: boolean): Window | null {
  if (fromOther && window.opener && !(window.opener as Window).closed) return window.opener as Window
  return window.open('', fromOther ? MAIN_TAB : OTHER_TAB)
}

/** Whether a tab just reached is a new, empty one. A tab showing the other copy's page can't be read, so it isn't. */
function blank(tab: Window): boolean {
  try { return tab.location.href === 'about:blank' } catch { return false }
}

function label(tab: Window, text: string) {
  try { tab.document.title = text; tab.document.body.textContent = text } catch { /* Not ours to write in. */ }
}

/** Bring a tab forward; where the browser won't, open its address instead. */
function bringForward(tab: Window, address: string) {
  tab.focus()
  window.setTimeout(() => { if (document.hasFocus() && document.visibilityState === 'visible') window.open(address, '_blank') }, FOCUS_MS)
}

export interface TabResult { address: string; blocked: boolean }

/** Send a tab reached in the click to its address: a new one comes forward by itself, one already open is asked to. */
function send(tab: Window | null, fresh: boolean, address: string): TabResult {
  if (!tab) return { address, blocked: true }
  tab.location.replace(address)
  if (fresh) tab.focus()
  else bringForward(tab, address)
  return { address, blocked: false }
}

/** "Open in a new tab" or "Open in your other tab": the world opens there, and this tab stays where it is. */
export async function openInTab(world: Pick<World, 'id' | 'name'>, tabs: Worlds['tabs']): Promise<TabResult> {
  const fromOther = !!tabs?.other
  const tab = reach(fromOther)
  const fresh = !!tab && blank(tab)
  if (tab && fresh) label(tab, `Opening ${world.name}…`)
  try {
    const { address } = await api<{ address: string }>(`/worlds/${world.id}/tab`, {})
    // A tab that was showing another world says once where it is now, and from which tab that came.
    return send(tab, fresh, tabAddress(address, tabs?.address ? { world: world.name, fromOther } : undefined))
  } catch (failure) {
    if (tab && fresh) tab.close()
    throw failure
  }
}

/** "Show that tab" and "Go to your main tab": the tab comes forward as it is, or opens again if it was closed. */
export function showTab(address: string, fromOther: boolean): TabResult {
  const tab = reach(fromOther)
  if (!tab) return { address, blocked: true }
  if (blank(tab)) { tab.location.replace(address); tab.focus() } else bringForward(tab, address)
  return { address, blocked: false }
}

/** On the way in: a tab moved to another world from the user's other tab says so once (src/features/worlds/arrival.ts),
 * and the address goes back to plain. */
export function noteArrival(store: (text: string) => void) {
  const moved = arrivedFrom(window.location.search)
  if (!moved) return
  store(movedLine(moved.world, moved.fromOther))
  window.history.replaceState(null, '', `${window.location.pathname}${window.location.hash}`)
}
