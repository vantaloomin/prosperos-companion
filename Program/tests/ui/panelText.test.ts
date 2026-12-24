import assert from 'node:assert/strict'
import test from 'node:test'
import { firstName } from '../../src/features/character/panelText.ts'

test('headings go by first name', () => {
  assert.equal(firstName(' Mira  Solano '), 'Mira')
  assert.equal(firstName('Jess'), 'Jess')
})
