import type { CastMember, Chat } from '../../types'

/** What being the main companion means (companion/characters.py `main_id`). */
export const MAIN_TIP = "Your main companion's posts can be written by your text model, automatic pictures are of their life, you're told about their posts, and they're first in turn to text you. Everyone else keeps their chat, their memories and their own days, and texts first too. Opening a chat never changes who it is."

export function mainOf(members: CastMember[]): CastMember | undefined {
  return members.find((member) => member.main)
}

export function isMain(members: CastMember[], id: string): boolean {
  return mainOf(members)?.id === id
}

/** Whether a chat's row says Main: only once there is another companion to tell them from. */
export function saysMain(chat: Pick<Chat, 'main'>, chats: Pick<Chat, 'kind'>[]): boolean {
  return !!chat.main && chats.filter((other) => other.kind === 'companion').length > 1
}

/** Under the button on the profile of someone about to become a companion. `name`: null while they have
 * none; `main`: null when there is nobody yet. */
export function ownChatText(name: string | null, main: string | null): string {
  const own = name ? `${name} gets a chat of their own.` : 'They get a chat of their own.'
  return main ? `${own} ${main} stays your main companion.` : own
}
