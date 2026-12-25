import assert from 'node:assert/strict'
import test from 'node:test'
import { firstText } from '../../src/features/conversation/firstText.ts'

test('the start of a chat says whose the first text is and offers the other', () => {
  const say = (who: 'you' | 'them', chosen = false, no_number = false) => firstText({ who, chosen, no_number }, 'Yasuo')
  assert.deepEqual(say('you', false, true), { line: "Yasuo doesn't have your number yet, so you text first.", swap: 'Give Yasuo your number', to: 'them' })
  assert.deepEqual(say('you', true), { line: 'You text first.', swap: 'Let Yasuo text first', to: 'them' })
  assert.deepEqual(say('them'), { line: 'Yasuo may text first.', swap: "I'll text first", to: 'you' })
  assert.equal(say('them', true).line, 'Yasuo will text first, once they have a moment.')
})
