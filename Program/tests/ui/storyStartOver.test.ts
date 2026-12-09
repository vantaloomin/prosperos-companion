import assert from 'node:assert/strict'
import test from 'node:test'
import { CLEAR_START_OVER_INTRO, clearLabel, endedChapter, startOverChoices, startOverGroups, startOverLabel, startOverLine, strangersText } from '../../src/features/story/startOverText.ts'

const person = (name: string, chapter: number | null, more: { companion_id?: string; meetings?: number; story_yes?: boolean } = {}) =>
  ({ key: name, name, role: 'barista', city: 'Baltimore', meetings: 1, chapter, companion_id: null as string | null, ...more })

test('a companion is never someone to start over with', () => {
  const people = [person('Dana Whitlock', 1), person('Mira Okafor', 1, { companion_id: 'c1' })]
  assert.deepEqual(startOverChoices(people).map((item) => item.name), ['Dana Whitlock'])
})

test('the checklist puts the chapter that just ended first', () => {
  const people = [person('Dana', 2), person('Tom', 1), person('Lee', null)]
  assert.equal(endedChapter({ number: 3 }), 2)
  assert.deepEqual(startOverGroups(people, 2).map(([heading, group]) => [heading, group.map((item) => item.name)]),
    [['Met in chapter 2', ['Dana']], ['Met earlier', ['Tom', 'Lee']]])
  // Everyone from the one chapter, or nobody from it: one list.
  assert.deepEqual(startOverGroups([people[0]], 2).map(([heading]) => heading), ['Met in chapter 2'])
  assert.deepEqual(startOverGroups(people.slice(1), 2).map(([heading]) => heading), [''])
  // No chapter waiting (the pages cleared from a story with one chapter): no heading to go by.
  assert.equal(endedChapter(null), null)
  assert.deepEqual(startOverGroups(people, null).map(([heading, group]) => [heading, group.length]), [['', 3]])
})

test('a row says who they are, how often they were met and a yes given in the story', () => {
  assert.equal(startOverLine(person('Dana', 1)), 'barista, Baltimore · met once')
  assert.equal(startOverLine(person('Dana', 1, { meetings: 2 })), 'barista, Baltimore · met twice')
  assert.equal(startOverLine(person('Dana', 1, { meetings: 3, story_yes: true })), 'barista, Baltimore · met 3 times · said yes')
})

test('the buttons count who is picked', () => {
  assert.equal(startOverLabel(0), 'Start over')
  assert.equal(startOverLabel(1), 'Start over with 1 person')
  assert.equal(startOverLabel(2), 'Start over with 2 people')
  assert.equal(clearLabel(0), 'Clear the pages')
  assert.equal(clearLabel(2), 'Clear and start over with 2 people')
  assert.equal(CLEAR_START_OVER_INTRO, "Anyone you tick below will be strangers again. They won't know your name or remember meeting you. They still live in town, and you can meet them again.")
})

test('the notice names them by first name', () => {
  const people = ['Dana Whitlock', 'Tom Reyes', 'Lee Park', 'Ana Cruz', 'Max Hale'].map((name) => ({ name }))
  assert.equal(strangersText(people.slice(0, 1)), "You're strangers again with Dana.")
  assert.equal(strangersText(people.slice(0, 2)), "You're strangers again with Dana and Tom.")
  assert.equal(strangersText(people.slice(0, 3)), "You're strangers again with Dana, Tom and Lee.")
  assert.equal(strangersText(people), "You're strangers again with Dana, Tom and 3 others.")
})
