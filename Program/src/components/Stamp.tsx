import { useSyncExternalStore } from 'react'
import { appNow } from '../appTime.ts'
import { clockTime, exactTime, listTime, relativeTime, stampNow } from '../when.ts'

// One timer for every timestamp on screen: each re-renders only when its minute changes.
const listeners = new Set<() => void>()
let timer: number | undefined
let shared = appNow()

function tick() {
  const next = appNow()
  if (Math.floor(next / 60_000) === Math.floor(shared / 60_000)) return
  shared = next
  listeners.forEach((listener) => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  if (timer === undefined) { timer = window.setInterval(tick, 10_000); tick() }
  return () => {
    listeners.delete(listener)
    if (!listeners.size) { window.clearInterval(timer); timer = undefined }
  }
}

/** The app's time, moving on once a minute: the same moment for every timestamp, whenever each was last drawn, so two
 * on one screen never disagree about which came first. */
function useSharedNow(): number {
  return useSyncExternalStore(subscribe, () => shared, () => shared)
}

/**
 * A timestamp: "5 minutes ago" and the like, with the exact date and time on hover. `clock` shows the clock
 * time instead, with the date once it is not today (Retro IM's "[9:14 PM]"); `short` the time today and only the date
 * before (a chat list).
 */
export function Stamp({ value, clock = false, short = false, className }: { value: string; clock?: boolean; short?: boolean; className?: string }) {
  const now = stampNow(value, useSharedNow(), appNow())
  const shown = short ? listTime(value, now) : clock ? clockTime(value, now) : relativeTime(value, now)
  return <time className={className} dateTime={value} title={exactTime(value)}>{shown}</time>
}
