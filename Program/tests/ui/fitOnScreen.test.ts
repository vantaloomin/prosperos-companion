import assert from 'node:assert/strict'
import { test } from 'node:test'
import { opensUp, shiftToFit } from '../../src/components/fitOnScreen.ts'

test('a pop-over that fits stays where it is', () => {
  assert.equal(shiftToFit(20, 300, 390), 0)
})

test('a pop-over running off the right edge of a phone moves back in', () => {
  assert.equal(shiftToFit(215, 508, 390), -126)
})

test('a pop-over running off the left edge moves back in', () => {
  assert.equal(shiftToFit(-30, 200, 390), 38)
})

test('a pop-over wider than the window keeps its start on screen', () => {
  assert.equal(shiftToFit(100, 600, 390), -92)
})

test('a menu in a scrolling chat opens upward only when it would run past the bottom and there is more room above', () => {
  const area = { top: 100, bottom: 800 }
  assert.equal(opensUp({ top: 700, bottom: 728 }, 260, area), true)
  assert.equal(opensUp({ top: 200, bottom: 228 }, 260, area), false)
  assert.equal(opensUp({ top: 200, bottom: 228 }, 900, area), false)
})
