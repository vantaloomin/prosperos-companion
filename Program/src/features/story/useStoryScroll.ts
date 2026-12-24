import { useEffect, useRef, type RefObject } from 'react'
import type { StoryMessage } from '../../types'
import { clearStoryTarget, storyTarget } from './storyTarget'

/** Put a chapter's heading at the top of the page. A story with one chapter has no heading, so it opens at its
 * first line. */
function showChapter(chapter: number, end: HTMLElement | null) {
  const heading = document.getElementById(`story-chapter-${chapter}`)
  if (heading) heading.scrollIntoView({ block: 'start' })
  else end?.parentElement?.scrollTo({ top: 0 })
}

/** Where the story's page rests: at its end, following new lines, unless it was opened at a chapter ("Read it" in a
 * companion's chat), which then stands at the top until something new is written. */
export function useStoryScroll(end: RefObject<HTMLElement | null>, lines: number, changed: unknown) {
  const target = useRef(storyTarget())
  const openedAt = useRef(lines)
  useEffect(() => {
    clearStoryTarget()
    if (target.current !== null && openedAt.current === lines) showChapter(target.current, end.current)
    else end.current?.scrollIntoView?.({ block: 'end' })
  }, [end, lines, changed])
}

/** How near the end still counts as being there. */
const NEAR_END = 24

/** Keeps the last line in view while the reader is at the end and the page around it changes: the bar opens or
 * closes, the weather's band arrives, a style or its font lays the lines out anew. A reader further up stays put. */
export function useStayAtEnd(end: RefObject<HTMLElement | null>, style: string) {
  const atEnd = useRef(true)
  useEffect(() => { if (atEnd.current) end.current?.scrollIntoView?.({ block: 'end' }) }, [end, style])
  useEffect(() => {
    const log = end.current?.parentElement
    if (!log || typeof ResizeObserver === 'undefined') return
    const near = () => log.scrollHeight - log.scrollTop - log.clientHeight < NEAR_END
    let top = log.scrollTop
    // Only scrolling up leaves the end: lines that grew since the last scroll (a font arriving) do not.
    const onScroll = () => {
      if (near()) atEnd.current = true
      else if (log.scrollTop < top) atEnd.current = false
      top = log.scrollTop
    }
    const settle = () => { if (atEnd.current) log.scrollTop = log.scrollHeight }
    const observer = new ResizeObserver(settle)
    atEnd.current = near()
    observer.observe(log)
    log.addEventListener('scroll', onScroll)
    document.fonts?.addEventListener('loadingdone', settle)
    return () => {
      observer.disconnect()
      log.removeEventListener('scroll', onScroll)
      document.fonts?.removeEventListener('loadingdone', settle)
    }
  }, [end])
}

/** Room left above a telling's first line when it is put under the header, so it does not touch the rule. */
const UNDER_HEADER = 12

/** Where the page rests after the pager goes to another telling of the newest reply (Iris, 1.5.4). One that fits
 * between the header and the row of buttons stays at the end, as `useStoryScroll` left it, so the pager is where it
 * was and tellings can be compared in place. A longer one opens at its first line, just under the header: reading
 * it from the start matters more than the pager staying put. `latest` is the latest line while its row of buttons
 * shows; only a change of telling under the same line, with the row there all along, is a paging. */
export function usePagedScroll(end: RefObject<HTMLElement | null>, latest: StoryMessage | null) {
  const line = latest?.id ?? null
  const version = latest?.version ?? 0
  const before = useRef<{ line: string | null; version: number }>({ line, version })
  useEffect(() => {
    const was = before.current
    before.current = { line, version }
    const log = end.current?.parentElement
    if (!log || !line || was.line !== line || was.version === version) return
    const first = log.querySelector<HTMLElement>(`[data-answers="${line}"]`)
    const row = log.querySelector<HTMLElement>('.story-actions')
    if (!first || !row || row.getBoundingClientRect().bottom - first.getBoundingClientRect().top + UNDER_HEADER <= log.clientHeight) return
    log.scrollTo({ top: log.scrollTop + first.getBoundingClientRect().top - log.getBoundingClientRect().top - UNDER_HEADER })
  }, [end, line, version])
}
