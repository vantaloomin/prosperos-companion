import assert from 'node:assert/strict'
import { test } from 'node:test'
import { emptyRequest, formFromPicks, runsHere, waited } from '../../src/features/character/drafting.ts'
import { pendingLine, type Proposal } from '../../src/features/sidecar/proposals.ts'

test('the form filled in by hand starts from the picks already made', () => {
  const form = formFromPicks({ ...emptyRequest('America/New_York'), name: ' Dana ', pronouns: 'they/them', age: 'thirties', idea: 'A night-shift nurse', vibe: 'Blunt' }, { id: 'baltimore', name: 'Baltimore', region: 'Maryland' })
  assert.deepEqual([form.name, form.pronouns, form.home_city, form.location, form.timezone], ['Dana', 'they/them', 'baltimore', 'Baltimore, Maryland', 'America/New_York'])
  assert.equal(form.identity, 'A night-shift nurse. In their thirties.')
  assert.equal(form.personality, 'Blunt')
  assert.equal(formFromPicks(emptyRequest('UTC')).identity, '')
})

test('a long wait is expected only from a model at home', () => {
  assert.ok(['http://127.0.0.1:5001/v1', 'http://localhost:11434', 'http://192.168.1.20:8080/v1'].every(runsHere))
  assert.ok(['https://api.anthropic.com/v1', 'https://10minutes.example.com', ''].every((address) => !runsHere(address)))
  assert.deepEqual([waited(9), waited(65)], ['9 s', '1 min 5 s'])
})

test('changes waiting in the sidecar say that nothing has changed yet', () => {
  const made = (...states: Proposal['status'][]) => pendingLine({ proposals: states.map((status, index) => ({ id: String(index), status }) as Proposal) })
  assert.equal(made('pending'), 'Nothing has changed yet. Apply the change you want.')
  assert.equal(made('pending', 'pending'), 'Nothing has changed yet. Apply the changes you want.')
  assert.equal(made('applied', 'pending'), 'One change is still waiting for you to apply.')
})
