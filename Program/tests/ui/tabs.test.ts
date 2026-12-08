import assert from 'node:assert/strict'
import test from 'node:test'
import { availableTabs, pickTab, searchSettings } from '../../src/features/settings/sections.ts'
import { arrivedIn, elsewhereLine, elsewhereTag, movedLine, openLabel, restingTitle, tabAddress } from '../../src/features/worlds/tabsText.ts'

test('the button says what pressing it will do', () => {
  assert.equal(openLabel({ other: false, address: null }), 'Open in a new tab')
  assert.equal(openLabel({ other: false, address: 'http://127.0.0.1:5000/' }), 'Open in your other tab')
  assert.equal(openLabel(undefined), 'Open in a new tab')
  // The other tab has Go there alone, which moves that tab itself.
  assert.equal(openLabel({ other: true, address: 'http://127.0.0.1:8775/' }), null)
  assert.equal(openLabel({ other: true, address: null }), null)
})

test('each tab keeps one name wherever it is read', () => {
  const open = { elsewhere: { address: 'http://127.0.0.1:5000/' } }
  const main = { other: false, address: 'http://127.0.0.1:5000/' }
  const other = { other: true, address: 'http://127.0.0.1:8775/' }
  assert.equal(elsewhereTag(open, main), ' · In your other tab')
  assert.equal(elsewhereLine(main), 'Open in your other tab')
  assert.equal(elsewhereTag(open, other), ' · In your main tab')
  assert.equal(elsewhereLine(other), 'Open in your main tab')
  assert.equal(elsewhereTag({ elsewhere: null }, main), '')
  assert.equal(elsewhereTag({}, undefined), '')
})

test('a tab moved to another world is told where it is', () => {
  const address = tabAddress('http://127.0.0.1:5000/', 'Grandport & Sons')
  assert.equal(address, 'http://127.0.0.1:5000/?arrived=Grandport%20%26%20Sons#conversation')
  const world = arrivedIn(new URL(address).search)
  assert.equal(world, 'Grandport & Sons')
  assert.equal(movedLine(world!), 'Now in Grandport & Sons, opened from your main tab.')
})

test('a tab opened for the first time arrives with no note', () => {
  assert.equal(tabAddress('http://127.0.0.1:5000/'), 'http://127.0.0.1:5000/#conversation')
  assert.equal(arrivedIn(''), null)
  assert.equal(arrivedIn('?arrived=%20'), null)
})

test('the resting page is named for a screen reader', () => {
  assert.equal(restingTitle('Givardon'), 'Givardon is resting')
  assert.equal(restingTitle(null), 'This world is resting')
})

test('the other tab leaves what belongs to the whole app to the main tab', () => {
  const ids = availableTabs(true, false, true).map((tab) => tab.id)
  assert.deepEqual(ids, ['general', 'realism', 'world', 'memory', 'devices', 'advanced'])
  assert.equal(pickTab('models', true, false, true), 'general')
  assert.equal(pickTab('realism', true, false, true), 'realism')
  assert.deepEqual(searchSettings('tailscale', true, false, true), [])
  assert.deepEqual(searchSettings('check for updates', true, false, true), [])
  assert.deepEqual(searchSettings('notifications', true, false, true).map((match) => match.section.heading), ['notifications-heading'])
  // The main tab keeps everything.
  assert.equal(availableTabs(true).length, 9)
  assert.equal(searchSettings('tailscale', true).length, 1)
})
