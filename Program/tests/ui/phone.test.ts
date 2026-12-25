import assert from 'node:assert/strict'
import { test } from 'node:test'
import { codeFromAddress, guessDeviceName, keyBytes, pairedText, linkParts, pushHint } from '../../src/features/phone/pairing.ts'
import { availableTabs, pickTab, searchSettings } from '../../src/features/settings/sections.ts'

test('the pairing link carries the code', () => {
  assert.equal(codeFromAddress('?pair=ABCD-EFGH'), 'ABCD-EFGH')
  assert.equal(codeFromAddress(''), '')
})

test('a phone gets a sensible starting name', () => {
  assert.equal(guessDeviceName('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)'), 'iPhone')
  assert.equal(guessDeviceName('Mozilla/5.0 (Linux; Android 15; Pixel 9) Mobile Safari'), 'Android phone')
  assert.equal(guessDeviceName('Mozilla/5.0 (X11; Linux x86_64)'), 'Phone')
})

test('a Tailscale link in an error can be opened', () => {
  const parts = linkParts('Open https://login.tailscale.com/f/serve?node=abc, allow it, then try again.')
  assert.deepEqual(parts.filter((part) => part.link).map((part) => part.text), ['https://login.tailscale.com/f/serve?node=abc'])
  assert.equal(parts.map((part) => part.text).join(''), 'Open https://login.tailscale.com/f/serve?node=abc, allow it, then try again.')
})

test('Phone access is under Devices, and Data stays off a phone', () => {
  assert.ok(availableTabs(true).some((tab) => tab.id === 'devices'))
  assert.ok(!availableTabs(true, true).some((tab) => tab.id === 'data'))
  assert.equal(pickTab('data', true, true), 'general')
  assert.deepEqual(searchSettings('tailscale', true).map((match) => match.section.heading), ['phone-heading'])
  assert.deepEqual(searchSettings('restore', true, true), [])
})

test('the push key turns into the bytes the browser wants', () => {
  assert.deepEqual([...keyBytes('AQID_w')], [1, 2, 3, 255])
})

test('iPhones are told to install first before push works', () => {
  assert.equal(pushHint(true, 'iPhone'), null)
  assert.match(pushHint(false, 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)') ?? '', /home screen/)
  assert.match(pushHint(false, 'Firefox') ?? '', /cannot/)
  assert.match(pushHint(true, 'Android', false) ?? '', /Tailscale https address/)
})

test('ids work on plain http pages, where randomUUID is missing', async () => {
  const { newId } = await import('../../src/ids.ts')
  const saved = crypto.randomUUID
  Object.defineProperty(crypto, 'randomUUID', { value: undefined, configurable: true })
  try {
    const id = newId()
    assert.match(id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
    assert.notEqual(newId(), id)
  } finally { Object.defineProperty(crypto, 'randomUUID', { value: saved, configurable: true }) }
})

test('a paired phone says when it was paired and last used', () => {
  const now = new Date(2026, 11, 24, 18, 0)
  const at = (...when: [number, number, number, number, number]) => new Date(...when).toISOString()
  assert.equal(pairedText(at(2026, 11, 20, 9, 0), at(2026, 11, 24, 12, 10), now), 'Paired Dec 20 · Last used today, 12:10 PM')
  assert.equal(pairedText(at(2025, 10, 2, 9, 0), at(2026, 11, 23, 8, 5), now), 'Paired Nov 2, 2025 · Last used Dec 23, 8:05 AM')
  assert.equal(pairedText(at(2026, 11, 20, 9, 0), null, now), 'Paired Dec 20 · Not used yet')
})
