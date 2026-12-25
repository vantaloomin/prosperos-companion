import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from 'react'
import type { LucideIcon } from 'lucide-react'
import { useFitOnScreen, useRoomBelow } from './fitOnScreen'

/**
 * The ⋯ and + menus (style guide: secondary actions for one object, or things you add): an icon button that opens a
 * short list. Each item is an icon, a label and an optional quiet value on the right ("off", "2+ companions").
 * Escape, a pick or a click outside closes it; the arrow keys move between items. With `trigger` the button shows words
 * instead of the icon alone (a post's React).
 */
export interface MenuItem {
  label: string
  icon?: LucideIcon
  /** An icon already drawn, in place of `icon`. */
  glyph?: ReactNode
  value?: string
  disabled?: boolean
  /** Takes something away: shown in the danger colour, and listed last. */
  danger?: boolean
  onSelect: () => void
}

export type MenuEntry = MenuItem | 'separator'

interface MenuProps {
  /** The button's accessible name and tooltip ("More", "New"). */
  label: string
  icon: LucideIcon
  /** What the button shows in place of its bare icon, as a quiet text button. */
  trigger?: ReactNode
  items: MenuEntry[]
  /** Which edge the list lines up with, and whether it opens upward (from the composer). */
  align?: 'start' | 'end'
  up?: boolean
  /** Shown under the items, such as the chat style previews. A button in it closes the menu like an item. */
  footer?: ReactNode
  className?: string
  /** A dot on the button, for something waiting inside. */
  dot?: boolean
  /** Pressing the button leaves focus where it is (the message box), so a phone's keyboard and layout don't jump mid-tap. */
  keepFocus?: boolean
  /** The button sits in something that scrolls (a message in its chat): the list opens upward where there is more room. */
  inScroll?: boolean
  /** Called as the list opens, to close whatever else is open. */
  onOpen?: () => void
}

export function Menu({ label, icon: Icon, trigger, items, align = 'end', up, footer, className, dot, keepFocus, inScroll, onOpen }: MenuProps) {
  const [open, setOpen] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  useFitOnScreen(panel, open)
  const flipped = useRoomBelow(panel, open, inScroll)
  useCloseOutside(open, panel, button, setOpen)
  useEffect(() => { if (open) firstItem(panel.current)?.focus() }, [open])
  // Focus goes back to the button, unless the pick moved it on (a dialog it opened).
  const close = () => {
    const active = document.activeElement
    setOpen(false)
    if (!active || active === document.body || panel.current?.contains(active)) button.current?.focus()
  }
  const onKey = (event: KeyboardEvent) => {
    if (event.key === 'Escape') { event.stopPropagation(); close() } else if (event.key === 'Tab') setOpen(false)
    else moveFocus(event, panel.current)
  }
  return (
    <span className={className ? `menu-anchor ${className}` : 'menu-anchor'} onKeyDown={onKey}>
      <button ref={button} type="button" className={trigger ? 'text-button' : 'icon-button'} aria-label={label} title={trigger ? undefined : label} aria-haspopup="menu" aria-expanded={open} onMouseDown={keepFocus ? (event) => event.preventDefault() : undefined} onClick={() => { if (!open) onOpen?.(); setOpen(!open) }}>
        {trigger ?? <Icon aria-hidden="true" />}{dot && <span className="nav-dot" aria-hidden="true" />}
      </button>
      {open && <div ref={panel} className={popClass(align, up || flipped)} role="menu" aria-label={label} onClick={(event) => { if ((event.target as HTMLElement).closest('button')) close() }}>
        {items.map((entry, index) => entry === 'separator' ? <hr key={`sep-${index}`} className="menu-sep" /> : <MenuButton key={index} item={entry} />)}
        {footer}
      </div>}
    </span>
  )
}

function popClass(align: string, up: boolean): string {
  return ['menu-pop', align, up && 'up'].filter(Boolean).join(' ')
}

function MenuButton({ item }: { item: MenuItem }) {
  const { label, icon: Icon, glyph, value, disabled, danger, onSelect } = item
  return (
    <button type="button" role="menuitem" className={danger ? 'menu-item danger' : 'menu-item'} disabled={disabled} onClick={onSelect}>
      {Icon ? <Icon aria-hidden="true" /> : glyph}<span className="menu-label">{label}</span>{value && <span className="menu-value">{value}</span>}
    </button>
  )
}

function items(panel: HTMLElement | null): HTMLElement[] {
  return panel ? [...panel.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled), [role="menuitemradio"]:not(:disabled)')] : []
}

function firstItem(panel: HTMLElement | null): HTMLElement | undefined {
  return items(panel)[0]
}

/** Up and down (or left and right, for items in a row) move between the items, wrapping at the ends; Home and End jump
 * to them. */
function moveFocus(event: KeyboardEvent, panel: HTMLElement | null) {
  const list = items(panel)
  if (!list.length) return
  const at = list.indexOf(document.activeElement as HTMLElement)
  const next = { ArrowDown: at + 1, ArrowRight: at + 1, ArrowUp: at - 1, ArrowLeft: at - 1, Home: 0, End: list.length - 1 }[event.key]
  if (next === undefined) return
  event.preventDefault()
  list[(next + list.length) % list.length].focus()
}

function useCloseOutside(open: boolean, panel: RefObject<HTMLElement | null>, button: RefObject<HTMLElement | null>, setOpen: (open: boolean) => void) {
  useEffect(() => {
    if (!open) return
    const outside = (event: PointerEvent) => {
      const target = event.target as Node
      if (!panel.current?.contains(target) && !button.current?.contains(target)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open, panel, button, setOpen])
}
