import assert from 'node:assert/strict'
import { test } from 'node:test'
import { nameMatches, othersStay, removedSummary } from '../../src/features/character/startOverText.ts'

const preview = { name: 'Mira', messages: 12, memories: 1, timelines: 2, images: 0, versions: 3, adapters: 1, references: 0, training: false, others: [] as string[], main: true }

test('starting over lists the history; deleting adds who they are', () => {
  assert.equal(removedSummary(preview, 'reset'), '12 messages, 1 memory and all 2 timelines')
  assert.equal(removedSummary(preview, 'delete'), '12 messages, 1 memory, all 2 timelines, 3 character versions and 1 adapter')
  assert.equal(removedSummary({ ...preview, timelines: 1 }, 'reset'), '12 messages and 1 memory')
  const none = { ...preview, messages: 0, memories: 0, timelines: 1 }
  assert.equal(removedSummary({ ...none, messages: 1 }, 'reset'), '1 message')
  assert.equal(removedSummary(none, 'reset'), '')
})

test('the typed name ignores case and spaces but never matches empty', () => {
  assert.ok(nameMatches(' mira ', 'Mira'))
  assert.ok(!nameMatches('Mir', 'Mira'))
  assert.ok(!nameMatches('  ', ''))
})

test('with other companions, only the one named is affected', () => {
  assert.equal(othersStay({ name: 'Dana', others: ['Mira'], main: true }, 'reset'), 'Only Dana is affected; Mira stays as they are.')
  assert.equal(othersStay({ name: 'Dana', others: ['Mira', 'Jo', 'Sam'], main: true }, 'delete'), 'Only Dana is affected; Mira, Jo and Sam stay as they are. Mira becomes your main companion.')
  assert.equal(othersStay({ name: 'Dana', others: ['Mira'], main: false }, 'delete'), 'Only Dana is affected; Mira stays as they are.')
})
