import assert from 'node:assert/strict'
import test from 'node:test'
import { availableTabs, pickTab, searchSettings } from '../../src/features/settings/sections.ts'
import { arrivedFrom, elsewhereTag, movedLine, openLabel, tabAddress } from '../../src/features/worlds/tabsText.ts'

test('the button says what pressing it will do', () => {
  assert.equal(openLabel({ other: false, address: null }), 'Open in a new tab')
  assert.equal(openLabel({ other: false, address: 'http://127.0.0.1:5000/' }), 'Open in your other tab')
  assert.equal(openLabel({ other: true, address: 'http://127.0.0.1:8775/' }), 'Open in your other tab')
  // The other tab cannot start a tab of its own once the main copy is gone.
  assert.equal(openLabel({ other: true, address: null }), null)
  assert.equal(openLabel(undefined), 'Open in a new tab')
})

test('a world open in the other tab says so in the list', () => {
  assert.equal(elsewhereTag({ elsewhere: { address: 'http://127.0.0.1:5000/' } }), ' · In your other tab')
  assert.equal(elsewhereTag({ elsewhere: null }), '')
  assert.equal(elsewhereTag({}), '')
})

test('a tab moved to another world is told where it is and from which tab', () => {
  const address = tabAddress('http://127.0.0.1:5000/', { world: 'Grandport & Sons', fromOther: false })
  assert.equal(address, 'http://127.0.0.1:5000/?arrived=Grandport%20%26%20Sons&from=main#conversation')
  const moved = arrivedFrom(new URL(address).search)
  assert.deepEqual(moved, { world: 'Grandport & Sons', fromOther: false })
  assert.equal(movedLine(moved!.world, moved!.fromOther), 'Now in Grandport & Sons. You opened it here from your main tab.')
  assert.equal(movedLine('Elsewhere', true), 'Now in Elsewhere. You opened it here from your other tab.')
})

test('a tab opened for the first time arrives with no line', () => {
  assert.equal(tabAddress('http://127.0.0.1:5000/'), 'http://127.0.0.1:5000/#conversation')
  assert.equal(arrivedFrom(''), null)
  assert.equal(arrivedFrom('?arrived=%20'), null)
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
