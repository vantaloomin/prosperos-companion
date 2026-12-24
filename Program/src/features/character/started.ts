/** Someone the user just started talking to: their chat opens with a line that says so, with Undo, until it is left or
 * they write (companion/cast.py `undo_start`). Kept in this tab, since every view reloads for the new chat. */
const KEY = 'companion:started'

/** `name`: their first name. */
export interface Started { id: string; name: string }

export function started(who: Started) {
  try { sessionStorage.setItem(KEY, JSON.stringify(who)) } catch { /* No line, nothing lost. */ }
}

/** The line for this companion's chat, once. Another companion's chat leaves it alone. */
export function takeStarted(companionId: string): Started | null {
  try {
    const found = JSON.parse(sessionStorage.getItem(KEY) ?? 'null') as Started | null
    if (found?.id !== companionId) return null
    sessionStorage.removeItem(KEY)
    return found
  } catch { return null }
}
