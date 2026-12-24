import assert from 'node:assert/strict'
import test from 'node:test'
import { changedBody, draftOf, homeMoved, newDraft, readyToMake } from '../../src/features/worlds/personaDraft.ts'
import type { Persona, World } from '../../src/types.ts'

const persona = { id: 'p1', name: 'Sam', gender: '', age: 34, about: '', looks: '', birthday: '04-23', pets: [] } as unknown as Persona
const world = { id: 'w1', city_id: 'canton', home: { city_id: 'canton', neighbourhood: 'mill' } } as unknown as World

test('only what changed is sent, and nothing half typed', () => {
  const saved = draftOf(persona, world)
  assert.equal(changedBody(saved, saved), null)
  assert.deepEqual(changedBody({ ...saved, about: 'Bakes bread.', age: '3', birthday: '05-' }, saved), { about: 'Bakes bread.' })
  assert.deepEqual(changedBody({ ...saved, age: '' }, saved), { age: null })
  assert.deepEqual(changedBody({ ...saved, birthday: '05-01' }, saved), { birthday: '05-01' })
  assert.equal(homeMoved(saved, saved), false)
  assert.equal(homeMoved({ ...saved, home: { city_id: 'leeds', neighbourhood: '' } }, saved), true)
})

test('a new persona needs a name and no half-typed age', () => {
  assert.equal(readyToMake(newDraft()), false)
  assert.equal(readyToMake({ ...newDraft(), name: 'Sam' }), true)
  assert.equal(readyToMake({ ...newDraft(), name: 'Sam', age: '7' }), false)
})
