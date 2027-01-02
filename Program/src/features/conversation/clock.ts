import { appDate } from '../../appTime.ts'
import { useEffect, useState } from 'react'
import { DATE_LOCALE } from '../../when.ts'

/** "Fri 00:20": the weekday in English like the words around it ("ven. 00:20 their time", Dove 2027-01-01), the clock in
 * the PC's own 12 or 24 hours. */
function clockText(timeZone: string, now: Date, weekday: boolean) {
  const format = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit', weekday: weekday ? 'short' : undefined, timeZone })
  const day = new Intl.DateTimeFormat(DATE_LOCALE, { weekday: 'short', timeZone }).format(now)
  return format.formatToParts(now).map((part) => part.type === 'weekday' ? day : part.value).join('')
}

export function localTime(timezone: string, now: Date) {
  try { return clockText(timezone, now, true) } catch { return null }
}

const dayIn = (now: Date, timeZone?: string) => new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone }).format(now)

/** The phone's short time: "9:51 PM", with the weekday only when their day is not yours ("Mon 9:51 PM"). */
export function shortTime(timezone: string, now: Date, yourZone?: string) {
  try {
    return clockText(timezone, now, dayIn(now, timezone) !== dayIn(now, yourZone))
  } catch { return null }
}

/** The time where the companion lives, kept current while it is on screen. `short` is the phone's form. */
export function useLocalTime(timezone: string, short = false) {
  const [now, setNow] = useState(() => appDate())
  useEffect(() => { const timer = window.setInterval(() => setNow(appDate()), 30_000); return () => window.clearInterval(timer) }, [])
  return short ? shortTime(timezone, now) : localTime(timezone, now)
}
