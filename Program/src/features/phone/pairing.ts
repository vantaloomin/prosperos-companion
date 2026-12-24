// Plain helpers for pairing a phone, kept free of imports so tests/ui can load them directly.

/** A pairing code arrives in the link the PC shows (https://pc.tailnet.ts.net/?pair=ABCD-EFGH). */
export function codeFromAddress(search: string): string {
  return new URLSearchParams(search).get('pair')?.trim() ?? ''
}

/** A starting name for the device list on the PC; the user can change it before pairing. */
export function guessDeviceName(userAgent: string): string {
  if (/iPhone/.test(userAgent)) return 'iPhone'
  if (/iPad/.test(userAgent)) return 'iPad'
  if (/Android/.test(userAgent)) return /Mobile/.test(userAgent) ? 'Android phone' : 'Android tablet'
  return 'Phone'
}

/** Splits text around https links so a link Tailscale sends (to allow https) can be opened. */
export function linkParts(text: string): { text: string; link: boolean }[] {
  return text.split(/(https:\/\/[^\s]+[^\s.,)])/).filter(Boolean).map((part) => ({ text: part, link: /^https:\/\//.test(part) }))
}

/** "Paired Dec 20 · Last used today, 12:10 PM": a paired phone's dates as people say them, with the year once it is
 * another one. */
export function pairedText(paired: string, lastUsed: string | null, now: Date): string {
  const day = (when: Date) => when.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: when.getFullYear() === now.getFullYear() ? undefined : 'numeric' })
  if (!lastUsed) return `Paired ${day(new Date(paired))} · Not used yet`
  const used = new Date(lastUsed)
  const said = used.toDateString() === now.toDateString() ? 'today' : day(used)
  return `Paired ${day(new Date(paired))} · Last used ${said}, ${used.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}`
}

/** The push key as the browser wants it (pushManager.subscribe's applicationServerKey). */
export function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const text = atob(base64url.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - base64url.length % 4) % 4))
  return Uint8Array.from(text, (letter) => letter.charCodeAt(0))
}

/** iPhones only offer push to the Companion once it is opened from the home screen, and no browser offers it
 * to a plain http page (home Wi-Fi, or the Tailscale backup address). */
export function pushHint(supported: boolean, userAgent: string, secure = true): string | null {
  if (!secure) return 'Notifications only work when the phone opens the Companion at its Tailscale https address, not over home Wi-Fi or the backup address.'
  if (supported) return null
  if (/iPhone|iPad/.test(userAgent)) return 'On an iPhone, add the Companion to your home screen first (Share, then Add to Home Screen), and open it from there.'
  return 'This browser cannot get notifications while the app is closed.'
}
