import assert from 'node:assert/strict'
import { test } from 'node:test'
import { aboutChange, ageClamp, noteCount, aboutForm, displayName, knowingChoices, knowingHint, knowingText, personFacts, personNow, personTies, personWork, placeWords, rowNow, tieChoices } from '../../src/features/today/circleText.ts'
import type { CirclePerson } from '../../src/types.ts'

const person = (extra: Partial<CirclePerson> = {}): CirclePerson => ({
  id: 'p', key: 'circle:t:0', name: 'Ebony', role: 'friend', status: 'active', revision: 1, career: 'Nurse', employer: null,
  neighborhood: null, city: 'Baltimore', now: null, recent: [], ...extra,
})

test('facts lead with the relationship and add closeness only when it is not close', () => {
  assert.equal(personFacts(person({ closeness: 'close', pronouns: 'she/her', age: 40 })), 'friend · she/her · 40')
  assert.equal(personFacts(person({ closeness: 'occasional' })), 'friend (occasional)')
})

test('now reads out of town, asleep, a block or free', () => {
  assert.equal(personNow(person({ local: false })), 'Lives out of town')
  const block = { key: 'w', label: 'Registered nurse', kind: 'work', days: [0], start: '09:00', end: '17:00', themes: [] }
  assert.equal(personNow(person({ now: block as CirclePerson['now'] })), 'Right now: Registered nurse')
  assert.equal(personNow(person({ now: { ...block, kind: 'sleep' } as CirclePerson['now'] })), 'Asleep right now')
  assert.equal(personNow(person({ now: { ...block, kind: 'sleep', label: 'In the hospital', stay: 'hospital' } as CirclePerson['now'] })), 'Right now: In the hospital')
  assert.equal(personNow(person()), 'Free right now')
})

test('work and name fall back gracefully', () => {
  assert.equal(personWork(person({ employer: 'Mercy Hospital' })), 'Nurse, Mercy Hospital')
  assert.equal(personWork(person({ career: null })), null)
  assert.equal(displayName(person({ full_name: 'Ebony Carter' })), 'Ebony Carter')
  assert.equal(displayName(person()), 'Ebony')
  assert.equal(displayName(person({ name: 'Rowan', full_name: 'Ebony Carter' })), 'Rowan')
})

test('ties name a partner first, then who else they know', () => {
  assert.equal(personTies(person()), null)
  assert.equal(personTies(person({ knows: [{ id: 'a', name: 'Ana', how: 'family' }, { id: 'r', name: 'Rui', how: 'married' }] })),
    'Married to Rui. Knows Ana (family).')
  // Two dads before they could marry (circle.py could_marry).
  assert.equal(personTies(person({ knows: [{ id: 'p', name: 'Phuc', how: 'partners' }] })), 'Partners with Phuc.')
})

test('one-sided ties say who knows of whom', () => {
  assert.equal(personTies(person({ knows: [{ id: 'k', name: 'Kaito', how: 'knows of' }, { id: 'n', name: 'Nari', how: 'known by' }, { id: 'a', name: 'Ana', how: 'friends' }] })),
    'Knows Ana (friends). Knows of Kaito. Nari knows of Ebony.')
  assert.deepEqual(tieChoices('Nari', 'Kaito').slice(-2).map((choice) => choice.label), ['Nari knows of Kaito', 'Kaito knows of Nari'])
  assert.equal(knowingText(person({ knowing: 'they' }), 'Sett'), "Ebony knows of Sett · they haven't met")
  assert.equal(knowingText(person({ knowing: 'companion' }), 'Sett'), "Sett knows of Ebony · they haven't met")
  assert.equal(knowingText(person({ knowing: 'both' }), 'Sett'), null)
  assert.deepEqual(knowingChoices('', 'Sett').map((choice) => choice.label), ['They know each other', 'They know of Sett', 'Sett knows of them'])
  assert.equal(knowingHint('they', 'Amaya', 'Sett'), "Amaya knows of Sett, but they haven't met. Sett won't make plans with Amaya.")
  assert.equal(knowingHint('both', 'Amaya', 'Sett'), '')
})

test('parents who parted in an older city read separated, not divorced', () => {
  assert.equal(personTies(person({ knows: [{ id: 'r', name: 'Rui', how: 'separated' }, { id: 'a', name: 'Ana', how: 'family' }] })),
    'Separated from Rui. Knows Ana (family).')
  assert.equal(personTies(person({ knows: [{ id: 'r', name: 'Rui', how: 'divorced' }] })), 'Divorced from Rui.')
})

test('the edit form starts from the person and sends only what changed', () => {
  const form = aboutForm(person({ pronouns: 'she/her', age: 40, employer: 'Mercy' }))
  assert.deepEqual(form.values, { name: 'Ebony', role: 'friend', pronouns: 'she/her', job: 'Nurse', employer: 'Mercy', age: '40', local: 'here', note: '', start: '', knowing: '' })
  assert.deepEqual(aboutChange(form.values, { ...form.values }, false), {})
  assert.deepEqual(aboutChange(form.values, { ...form.values, job: ' ER nurse ', age: '41', local: 'away', name: '' }, false),
    { job: 'ER nurse', age: 41, local: false })
  // Where they start: a pick is sent as a number, the app's pick again as 0.
  assert.deepEqual(aboutChange(form.values, { ...form.values, start: '3' }, false), { start_stage: 3 })
  assert.deepEqual(aboutChange({ ...form.values, start: '3' }, { ...form.values, start: '' }, false), { start_stage: 0 })
  // Whether they know the companion: the app's pick stays '' until the user says, and '' hands it back.
  assert.deepEqual(aboutChange(form.values, { ...form.values, knowing: 'they' }, false), { knowing: 'they' })
  assert.deepEqual(aboutChange({ ...form.values, knowing: 'they' }, { ...form.values, knowing: '' }, false), { knowing: '' })
  assert.equal(aboutForm(person({ knowing: 'they' })).values.knowing, '')
  assert.equal(aboutForm(person({ knowing: 'they', knowing_set: true })).values.knowing, 'they')
  // A coworker's "Works with Dana" is not offered as a job to edit.
  assert.equal(aboutForm(person({ career: 'Works with Dana', works_with_companion: true })).values.job, '')
})

test('adding someone sends only what was filled in', () => {
  const empty = aboutForm().values
  assert.deepEqual(aboutChange(empty, { ...empty, name: 'Mo', job: 'barista' }, true), { name: 'Mo', job: 'barista' })
  assert.deepEqual(aboutChange(empty, { ...empty, name: 'Mo', local: 'away', age: '30' }, true), { name: 'Mo', age: 30, local: false })
  assert.deepEqual(aboutChange(empty, { ...empty, name: 'Mo', local: 'here' }, true), { name: 'Mo', local: true })
  assert.deepEqual(aboutChange(empty, { ...empty, name: 'Mo', start: '2' }, true), { name: 'Mo', start_stage: 2 })
})

test('the age box keeps an age in range and says so, past the most only for their own age', () => {
  assert.deepEqual(ageClamp('', ''), { value: '', note: '' })
  assert.deepEqual(ageClamp('400', '44'), { value: '120', note: 'Kept at 120, the most.' })
  assert.deepEqual(ageClamp('300', '300'), { value: '300', note: '' })
  assert.deepEqual(ageClamp('9', '44'), { value: '16', note: 'Kept at 16, the least.' })
})

test('the note counts only near its limit, and a workplace alone reads as one', () => {
  assert.equal(noteCount('short'), '')
  assert.equal(noteCount('x'.repeat(260)), '260 of 300')
  assert.equal(personWork(person({ career: null, employer: 'Charm City Ink' })), 'Works at Charm City Ink')
})

test('where they live reads aboard and off a ship or station', () => {
  assert.deepEqual(placeWords(), { here: 'In town', away: 'Out of town' })
  assert.deepEqual(placeWords('ship'), { here: 'Aboard the ship', away: 'Off the ship' })
  assert.deepEqual(placeWords('station'), { here: 'On the station', away: 'Off the station' })
  assert.equal(personNow(person({ local: false }), 'ship'), 'Lives off the ship')
  assert.equal(personNow(person({ local: false }), 'station'), 'Lives off the station')
})

test('a one-line row ends with what they are up to, and with nothing where its heading says it', () => {
  const block = { key: 'w', label: 'at work', kind: 'work', days: [0], start: '09:00', end: '17:00', themes: [] }
  assert.equal(rowNow(person({ now: block as CirclePerson['now'] })), 'At work')
  assert.equal(rowNow(person({ local: false })), 'Lives out of town')
  assert.equal(rowNow(person({ status: 'removed' })), 'Removed')
  assert.equal(rowNow(person({ late: '2026-01-01' })), '')
  assert.equal(rowNow(person({ estranged: true } as Partial<CirclePerson>)), '')
})
