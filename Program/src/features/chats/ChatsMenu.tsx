import { Heart, LockKeyhole, Plus, UserPlus, UsersRound } from 'lucide-react'
import type { View } from '../../companion'
import { Menu } from '../../components/Menu'
import { useCast } from '../groups/groupState'
import { useEraWords } from '../world/useEraWords'
import { openNewGroup } from './newGroupStore'
import { newGroupNeeds } from './chatText'

/** The Chats list's + (and, where Feed has no list to show, the chat header's, as `label` "New chat"): a new companion, a new group (once there are two companions), someone new on Matchlight, and Secrets. */
export function ChatsMenu({ go, up = false, label = 'New', align = 'end', className = '' }: { go: (view: View) => void; up?: boolean; label?: string; align?: 'start' | 'end'; className?: string }) {
  const companions = useCast().data?.members.length ?? 0
  const dating = useEraWords().dating_tab
  const needs = newGroupNeeds(companions)
  return <Menu label={label} icon={Plus} align={align} up={up} className={`chats-menu ${className}`.trim()} items={[
    { label: 'New companion', icon: UserPlus, onSelect: () => go(companions ? 'another' : 'character') },
    { label: 'New group', icon: UsersRound, value: needs, disabled: !!needs, onSelect: () => openNewGroup() },
    { label: `Find someone on ${dating}`, icon: Heart, onSelect: () => go('dating') },
    { label: 'Secrets', icon: LockKeyhole, onSelect: () => go('secrets') },
  ]} />
}
