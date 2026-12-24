import { useEffect, useRef, useState, type MouseEvent, type PointerEvent, type ReactNode } from 'react'
import type { Message } from '../../types'
import { Copy } from 'lucide-react'
import { MessageSheet } from './MessageSheet'

/** What a sheet needs of a message: a chat's, or a line of the Story (src/features/story/Story.tsx). */
export interface Held { text: string; role: string }
export type Act<T extends Held = Message> = (message: T) => void
/** A label, its icon, what it does and, for one that takes something away, `danger` (shown last, in the danger colour). */
export type Action<T extends Held = Message> = [string, ReactNode, Act<T>, 'danger'?]

function copy(message: Held) {
  void navigator.clipboard?.writeText(message.text).catch(() => undefined)
}

const HOLD_MS = 450
const SLOP_PX = 10

/** Everything that can be done to a message, Copy first: the phone's sheet and the ⋯ menu beside a message (TurnView.tsx)
 * list the same, in the same order. */
function withCopy<T extends Held>(message: T, actions: Action<T>[]): Action<T>[] {
  return actions.length && message.text.trim() ? [['Copy', <Copy key="icon" aria-hidden="true" />, copy], ...actions] : actions
}

/** Phones: press and hold a message, as in Messages, WhatsApp or Google Messages, to open its actions in a sheet
 * from the bottom of the screen. Only touch starts it; a mouse keeps the hover actions (TurnView.tsx). */
export function useMessageSheet<T extends Held = Message>(message: T, own: Action<T>[], picture?: string | null) {
  const actions = withCopy(message, own)
  const [open, setOpen] = useState(false)
  const [pressing, setPressing] = useState(false)
  const timer = useRef<number | undefined>(undefined)
  const start = useRef<{ x: number; y: number } | null>(null)
  const cancel = () => { window.clearTimeout(timer.current); start.current = null; setPressing(false) }
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const available = actions.length > 0
  const press = available ? {
    onPointerDown: (event: PointerEvent) => {
      // Holding a picture opens the sheet too (its New picture and Remove are there); a tap still opens it full size.
      if (event.pointerType !== 'touch' || (event.target as HTMLElement).closest('button:not(.photo-open), a, input, textarea, select')) return
      start.current = { x: event.clientX, y: event.clientY }
      setPressing(true)
      timer.current = window.setTimeout(() => {
        cancel()
        navigator.vibrate?.(8)
        setOpen(true)
      }, HOLD_MS)
    },
    // Scrolling or dragging is not a press.
    onPointerMove: (event: PointerEvent) => {
      if (start.current && Math.hypot(event.clientX - start.current.x, event.clientY - start.current.y) > SLOP_PX) cancel()
    },
    onPointerUp: cancel,
    onPointerCancel: cancel,
    // Android's own long-press menu, and iOS text selection, would cover the sheet.
    onContextMenu: (event: MouseEvent) => { if (matchMedia('(hover: none)').matches) event.preventDefault() },
  } : {}
  const sheet = open ? <MessageSheet message={message} actions={actions} picture={picture} onClose={() => setOpen(false)} /> : null
  return { press, pressing, sheet, open: () => setOpen(true), actions }
}

