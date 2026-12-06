import assert from 'node:assert/strict'
import test from 'node:test'
import type { BackgroundMood, GroupMood } from '../../src/types.ts'

const mood = (over: Partial<GroupMood>): GroupMood => ({ feeling: 'sad', intensity: 2, text: 'Seems sad', reason: 'they were laid off', ignoring: null, ...over })
const under: BackgroundMood = { key: 'slammed', label: 'worn down', tone: 'low', reason: 'a slammed week at work' }

test('a mood says why, and since when once it has lingered past its first day', async () => {
  const { feelingText } = await import('../../src/features/today/moodText.ts')
  assert.equal(feelingText(mood({})), 'Seems sad: they were laid off.')
  assert.equal(feelingText(mood({ since: '2026-10-06' })), 'Seems sad since Tuesday: they were laid off.')
  assert.equal(feelingText(mood({ reason: null })), 'Seems sad.')
  assert.equal(feelingText(mood({ feeling: 'calm', text: 'Seems calm' })), '')
})

test('the background mood reads as underneath a mood, and on its own when they are calm', async () => {
  const { backgroundText } = await import('../../src/features/today/moodText.ts')
  assert.equal(backgroundText(under, false), 'Underneath, worn down: a slammed week at work.')
  assert.equal(backgroundText(under, true), 'Worn down lately: a slammed week at work.')
  assert.equal(backgroundText({ ...under, key: 'sunny', label: 'in a good stretch', tone: 'good', reason: 'a sunny spell, three clear days in a row' }, true), 'In a good stretch lately: a sunny spell, three clear days in a row.')
  assert.equal(backgroundText(null, true), '')
})

test('Their moods has four stops, and every preset sets one', async () => {
  const { MOOD_LEVELS } = await import('../../src/features/today/moodText.ts')
  const { REALISM_PRESETS } = await import('../../src/features/settings/presetChoices.ts')
  assert.deepEqual(MOOD_LEVELS.map((level) => level.label), ['Off', 'Light', 'True to life', 'Deeply felt'])
  assert.deepEqual(Object.fromEntries(REALISM_PRESETS.map((preset) => [preset.id, preset.life.moods_realism])), { real: 2, drama: 3, easy: 1, strings: 2 })
})
