import assert from 'node:assert/strict'
import { test } from 'node:test'
import { localTime, shortTime } from '../../src/features/conversation/clock.ts'

const midnight = new Date('2026-12-31T23:20:00Z')

test('their weekday is in English on a French PC', () => {
  const real = Intl.DateTimeFormat
  // The browser's own language stands in for "no locale given".
  Intl.DateTimeFormat = function (locale?: string, options?: Intl.DateTimeFormatOptions) { return new real(locale ?? 'fr-FR', options) } as unknown as typeof Intl.DateTimeFormat
  try {
    assert.equal(localTime('Europe/Paris', midnight), 'Fri 00:20')
    assert.equal(shortTime('Europe/Paris', midnight, 'Europe/Paris'), '0:20')
    assert.equal(shortTime('Europe/Paris', midnight, 'UTC'), 'Fri 00:20')
  } finally { Intl.DateTimeFormat = real }
})
