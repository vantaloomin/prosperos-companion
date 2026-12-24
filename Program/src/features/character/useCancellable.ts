import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../../api'

/** One request at a time that the user can cancel; leaving the page cancels it too, so no model writes for nobody. */
export function useCancellable() {
  const running = useRef<AbortController | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => () => running.current?.abort(), [])
  const cancel = useCallback(() => running.current?.abort(), [])
  /** Runs `work`; `failed` hears about a failure, but not about a cancel. */
  const run = async (work: (signal: AbortSignal) => Promise<void>, failed: (failure: unknown) => void) => {
    const mine = new AbortController()
    running.current = mine
    setBusy(true)
    try { await work(mine.signal) } catch (failure) {
      if (!mine.signal.aborted && !(failure instanceof ApiError && failure.code === 'cancelled')) failed(failure)
    } finally { setBusy(false) }
  }
  return { busy, run, cancel }
}
