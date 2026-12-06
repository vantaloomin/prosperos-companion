import assert from 'node:assert/strict'
import test from 'node:test'
import { AIM_LEVELS, aimMeta, aimValue, capital, earlier, latelyLine, pastMeta, stageTip, undoLine } from '../../src/features/character/aimsText.ts'
import type { Aim, AimsView, PastAim } from '../../src/types.ts'

const aim = (overrides: Partial<Aim> = {}): Aim => ({
  id: 'a1', kind: 'money', kind_label: 'Money and home', text: 'a place of their own', source: 'seeded', stage: 2,
  stage_text: 'halfway there', since: '2026-03-09', stage_on: '2026-10-05', on_hold: false, moves: true, lately: [], ...overrides,
})
const past = (overrides: Partial<PastAim> = {}): PastAim => ({
  id: 'p1', kind: 'work', text: 'a promotion at work', status: 'achieved', since: '2025-01-10', ended_on: '2026-02-20', ...overrides,
})
const view = (overrides: Partial<AimsView> = {}): AimsView => ({
  level: 2, aim: aim(), stages: ['just beginning', 'gaining ground', 'halfway there', 'nearly there', 'achieved'], past: [], undo: null, ...overrides,
})

test('the fold row says how far along they are, or that nothing is on their mind', () => {
  assert.equal(aimValue(view()), 'Halfway there')
  assert.equal(aimValue(view({ aim: null })), 'Nothing right now')
  assert.equal(capital('a place of their own'), 'A place of their own')
  assert.deepEqual(aimMeta(aim()), ['Money and home', 'since March 2026'])
  assert.deepEqual(aimMeta(aim({ on_hold: true })), ['Money and home', 'since March 2026', 'held up for now'])
  assert.deepEqual(AIM_LEVELS.map((level) => level.label), ['Off', 'Light', 'True to life', 'Dramatic'])
})

test('the stage tip says what moves it, and when nothing does', () => {
  assert.equal(stageTip(aim()), 'It moves when something real in their life helps it along. You can set it yourself, but they only bring up a stage they reached on their own.')
  assert.equal(stageTip(aim({ moves: false })), 'Nothing in their days moves this one on, so it stays where you set it.')
})

test('lately tells what they did, and a stage the player set as the player\'s', () => {
  const step = { on: '2026-10-05', kind: 'stage' as const, stage: 2, by_you: false }
  // Their own page: the lines leave their name out.
  assert.equal(latelyLine({ ...step, text: 'put by half of the money for a place of their own' }), 'Put by half of the money for a place of their own.')
  assert.equal(latelyLine({ ...step, kind: 'setback', text: 'had a rough review at work.' }), 'Had a rough review at work.')
  assert.equal(latelyLine({ ...step, text: 'halfway there', by_you: true }), 'You set it to halfway there.')
})

test('undo names the aim the player just ended, and earlier ones list how they ended', () => {
  const cleared = past({ id: 'p2', text: 'running a marathon', status: 'cleared', ended_on: '2026-10-05' })
  assert.equal(undoLine(view()), null)
  assert.equal(undoLine(view({ aim: null, past: [cleared, past()], undo: 'p2' })), 'They let go of running a marathon.')
  assert.equal(undoLine(view({ past: [cleared, past()], undo: 'p2' })), 'Picked in place of running a marathon.')
  assert.equal(undoLine(view({ aim: null, past: [{ ...cleared, status: 'achieved' }], undo: 'p2' })), 'They got there: running a marathon.')
  assert.deepEqual(earlier(view({ past: [cleared, past()], undo: 'p2' })).map((item) => item.id), ['p1'])
  assert.equal(pastMeta(past()), 'Got there · February 2026')
  assert.equal(pastMeta(past({ status: 'given_up' })), 'Gave it up · February 2026')
  assert.equal(pastMeta(past({ status: 'ended' })), 'Let go · February 2026')
  assert.equal(pastMeta(cleared), 'Cleared · October 2026')
})
