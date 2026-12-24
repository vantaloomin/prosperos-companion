import { useState } from 'react'

const OPEN = 'companion.story.barOpen'

/** Whether the Story's bar shows everything about the scene. Closed until opened, and kept in this browser only, as
 * the chat list's own state is. */
export function useBarOpen(): [boolean, (open: boolean) => void] {
  const [open, setOpen] = useState(() => { try { return localStorage.getItem(OPEN) === '1' } catch { return false } })
  return [open, (next) => {
    try { localStorage.setItem(OPEN, next ? '1' : '0') } catch { /* Still changes for this visit. */ }
    setOpen(next)
  }]
}
