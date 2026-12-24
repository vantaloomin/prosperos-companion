import type { Chat } from '../../types'
import { shown } from '../status/statusText.ts'
import { shownAt } from '../conversation/held.ts'

/** The line under a chat's name: their latest message, or yours with "You: " in front; their status before any. */
export function preview(chat: Pick<Chat, 'last' | 'name' | 'status'>): string {
  if (!chat.last) return shown(chat.status)?.text ?? `Say hi to ${chat.name}.`
  return chat.last.role === 'user' ? `You: ${chat.last.text}` : chat.last.text
}

/** Unread messages in the chats you are not looking at, for the Chats button. */
export function othersUnread(chats: Pick<Chat, 'kind' | 'id' | 'focus' | 'unread'>[], open: OpenChat = null): number {
  return chats.reduce((total, chat) => total + (isOpen(chat, open) ? 0 : chat.unread), 0)
}

/** A badge's number: 1 to 99, then "99+". */
export function badge(count: number): string {
  return count > 99 ? '99+' : String(count)
}

/** For screen readers: "Sally, 2 unread messages". */
export function chatLabel(chat: Pick<Chat, 'kind' | 'id' | 'name' | 'unread' | 'focus' | 'main'>, open: OpenChat = null, main = false): string {
  const parts = [chat.kind === 'group' ? `${chat.name} (group)` : chat.name]
  if (main) parts.push('main companion')
  if (chat.unread) parts.push(`${chat.unread} unread message${chat.unread === 1 ? '' : 's'}`)
  if (isOpen(chat, open)) parts.push('open now')
  return parts.join(', ')
}

/**
 * The newest message of theirs the user can see now, to mark the chat read up to. A held reply whose time
 * has not come is not shown yet (companion/life/pacing.py), so it is not read.
 */
export function readThrough(messages: { seq: number; role: string; status: string; held_until?: string | null }[], now: number): number | null {
  let seq: number | null = null
  for (const message of messages) {
    if (message.role !== 'companion' || message.status !== 'complete') continue
    if (message.held_until && Date.parse(message.held_until) > now) continue
    if (seq === null || message.seq > seq) seq = message.seq
  }
  return seq
}

/** When their newest unread message in the chat list came, if the open chat has not loaded it yet; else null. */
export function newInList(chats: Pick<Chat, 'kind' | 'id' | 'unread' | 'last'>[], companionId: string, messages: Parameters<typeof shownAt>[0][]): string | null {
  const chat = chats.find((item) => item.kind === 'companion' && item.id === companionId)
  if (!chat?.unread || chat.last?.role !== 'companion') return null
  const at = chat.last.at
  return messages.some((message) => shownAt(message) >= at) ? null : at
}

/** The narrowest and widest a resizable list may be, by style. */
export const WIDTHS: Record<string, { min: number; max: number; start: number }> = {
  list: { min: 200, max: 420, start: 280 },
  cast: { min: 150, max: 280, start: 200 },
  buddies: { min: 150, max: 320, start: 190 },
}

export function clampWidth(kind: string, width: number): number {
  const range = WIDTHS[kind] ?? WIDTHS.list
  return Math.round(Math.min(range.max, Math.max(range.min, width)))
}

/** Which chat is on screen: a group's while it is open, else the companion in focus. */
export type OpenChat = { kind: string; id: string } | null

export function isOpen(chat: Pick<Chat, 'kind' | 'id' | 'focus'>, open: OpenChat): boolean {
  return open ? chat.kind === open.kind && chat.id === open.id : chat.focus
}

/** Feed's strip has nothing to switch to while the only chat is the open one, so it hides. */
export function onlyOpen(chats: Pick<Chat, 'kind' | 'id' | 'focus'>[], open: OpenChat): boolean {
  return chats.length === 1 && isOpen(chats[0], open)
}

/** Unread messages by kind of chat, for the rail's Chats (companions) and Groups tabs. */
export function unreadOf(chats: Pick<Chat, 'kind' | 'unread'>[], kind: string): number {
  return chats.reduce((total, chat) => total + (chat.kind === kind ? chat.unread : 0), 0)
}

/** What New group still needs, shown on its menu item while it can't be used; nothing once it can. */
export function newGroupNeeds(companions: number): string | undefined {
  return companions < 2 ? '2+ companions' : undefined
}

/** The chats whose name holds what was typed in the list's search, ignoring case and accents. */
export function matching<T extends { name: string }>(chats: T[], query: string): T[] {
  const fold = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
  const wanted = fold(query.trim())
  return wanted ? chats.filter((chat) => fold(chat.name).includes(wanted)) : chats
}

/** The panel button's name: what pressing it does, and whether something new waits in the hidden list. */
export function listButtonLabel(shown: boolean, waiting: number): string {
  if (shown) return 'Hide the chat list'
  return waiting ? `Show the chat list, ${waiting} unread` : 'Show the chat list'
}
