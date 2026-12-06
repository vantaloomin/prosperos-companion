/** A one-time line for the chat after becoming a townsperson (BecomeThem), or after this page followed a switch
 * made on another screen: the page reloads into the new world, so it waits in this tab's session storage until the
 * chat shows it once. */
const KEY = 'companion:arrival'

export function arrive(name: string, companion: string | undefined) {
  const first = companion ? ` ${companion} is your first companion.` : ''
  try { sessionStorage.setItem(KEY, `You're ${name} now.${first} You can change anything about yourself in Worlds.`) } catch { /* No line, nothing lost. */ }
}

/** Another tab or the phone moved to another world, and this page came along (useFollowWorld, src/api.ts). */
export function followed(world?: string) {
  say(world ? `Now in ${world}. You switched worlds on another screen, so this one came too.`
    : 'Now in the world you opened on another screen. This one came too.')
}

function say(text: string) {
  try { sessionStorage.setItem(KEY, text) } catch { /* No line, nothing lost. */ }
}

const NOTE_KEY = 'companion:arrival-note'

/** A quiet note for the chat to show once, where nothing needs the user's attention: the main tab moved this tab to
 * another world (tabs.ts). It reads as one of the app's own lines in the chat, not a notice (Iris). */
export function note(text: string) {
  // It takes the place of the line this page may have kept on noticing the switch itself (`followed`).
  try { sessionStorage.setItem(NOTE_KEY, text); sessionStorage.removeItem(KEY) } catch { /* No note, nothing lost. */ }
}

/** The note, once. */
export function takeNote(): string | null {
  try {
    const text = sessionStorage.getItem(NOTE_KEY)
    sessionStorage.removeItem(NOTE_KEY)
    return text
  } catch { return null }
}

/** The line, once. */
export function takeArrival(): string | null {
  try {
    const text = sessionStorage.getItem(KEY)
    sessionStorage.removeItem(KEY)
    return text
  } catch { return null }
}
