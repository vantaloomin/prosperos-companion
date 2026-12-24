import assert from 'node:assert/strict'
import { test } from 'node:test'
import { isMain, mainOf, ownChatText, saysMain } from '../../src/features/character/mainText.ts'
import type { CastMember } from '../../src/types.ts'

const member = (id: string, main: boolean, open: boolean) => ({ id, name: id, main, open }) as CastMember

test('the main companion is the one marked main, whoever\'s chat is open', () => {
  const members = [member('Sett', true, false), member('Yasuo', false, true)]
  assert.equal(mainOf(members)?.id, 'Sett')
  assert.equal(isMain(members, 'Yasuo'), false)
  assert.equal(isMain([], 'Yasuo'), false)
})

test('a chat says Main only when there is another companion to tell them from', () => {
  const chats = [{ kind: 'companion' }, { kind: 'group' }] as const
  assert.equal(saysMain({ main: true }, [...chats]), false)
  assert.equal(saysMain({ main: true }, [...chats, { kind: 'companion' }]), true)
  assert.equal(saysMain({ main: false }, [...chats, { kind: 'companion' }]), false)
})

test('someone new gets their own chat and the main companion stays', () => {
  assert.equal(ownChatText('Yasuo', 'Sett'), 'Yasuo gets a chat of their own. Sett stays your main companion.')
  assert.equal(ownChatText(null, 'Sett'), 'They get a chat of their own. Sett stays your main companion.')
  assert.equal(ownChatText('Yasuo', null), 'Yasuo gets a chat of their own.')
})
