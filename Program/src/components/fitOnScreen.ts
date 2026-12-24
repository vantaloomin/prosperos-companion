import { useLayoutEffect, useState, type RefObject } from 'react'

const GUTTER = 8

/** How far to move a box sideways so all of it sits inside a window `width` wide, with a small gutter. */
export function shiftToFit(left: number, right: number, width: number): number {
  if (right > width - GUTTER) return Math.max(GUTTER - left, width - GUTTER - right)
  if (left < GUTTER) return GUTTER - left
  return 0
}

/** The right edge a pop-over must stay inside: the window's, or that of a scrolling card around it, which cuts it off. */
function rightLimit(element: HTMLElement): number {
  let limit = window.innerWidth
  for (let around = element.offsetParent; around && around !== document.body; around = around.parentElement) {
    if (getComputedStyle(around).overflowX !== 'visible') limit = Math.min(limit, around.getBoundingClientRect().right)
  }
  return limit
}

/**
 * Keeps a pop-over (a tip, a menu panel) wholly on screen while it is open: near the edge of a phone, or of the card
 * it is in, it moves sideways instead of running off it. It sets `--fit-shift`, which the pop-over's CSS adds to its transform.
 */
export function useFitOnScreen(ref: RefObject<HTMLElement | null>, open: boolean) {
  useLayoutEffect(() => {
    const element = ref.current
    if (!open || !element) return
    const fit = () => {
      element.style.setProperty('--fit-shift', '0px')
      const box = element.getBoundingClientRect()
      element.style.setProperty('--fit-shift', `${shiftToFit(box.left, box.right, rightLimit(element))}px`)
    }
    fit()
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [ref, open])
}

/** Whether a list `height` tall under a button opens upward: it runs past the bottom, and there is more room above. */
export function opensUp(button: { top: number; bottom: number }, height: number, area: { top: number; bottom: number }): boolean {
  const below = area.bottom - button.bottom
  return height + GUTTER > below && button.top - area.top > below
}

/** The box around an element that scrolls it, or the window. */
function scrollArea(element: HTMLElement): { top: number; bottom: number } {
  let around = element.parentElement
  while (around && getComputedStyle(around).overflowY === 'visible') around = around.parentElement
  return around?.getBoundingClientRect() ?? { top: 0, bottom: window.innerHeight }
}

/** For a menu inside something that scrolls: true when it should open upward (`opensUp`). Its height is held to the
 * room on that side, so every item can be reached. */
export function useRoomBelow(ref: RefObject<HTMLElement | null>, open: boolean, inScroll = false): boolean {
  const [up, setUp] = useState(false)
  useLayoutEffect(() => {
    const panel = ref.current, button = panel?.parentElement?.getBoundingClientRect()
    if (!open || !inScroll || !panel || !button) return
    const area = scrollArea(panel)
    const upward = opensUp(button, panel.scrollHeight, area)
    panel.style.maxHeight = `${Math.max((upward ? button.top - area.top : area.bottom - button.bottom) - GUTTER, 120)}px`
    setUp(upward)
  }, [ref, open, inScroll])
  return up
}
