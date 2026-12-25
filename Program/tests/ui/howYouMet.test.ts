import assert from 'node:assert/strict'
import { test } from 'node:test'
import { howYouMet } from '../../src/features/conversation/howYouMet.ts'

const met = (history_together: string) => howYouMet({ history_together, relationship: 'romance', starting_closeness: 1 })

test('how you know each other speaks to you, whoever wrote it', () => {
  assert.equal(met('Matched on Matchlight.'), 'Matched on Matchlight.')
  assert.equal(met('Matched on Matchlight. Has met the user in person twice.'), 'Matched on Matchlight. You have met in person twice.')
  assert.equal(met('Has met the user around town; the two of them are friends.'), 'You have met around town; the two of you are friends.')
  assert.equal(met('Has crossed paths with Mira twice, and has heard about the user through Mira.'), 'They have crossed paths with Mira twice, and have heard about you through them.')
  assert.equal(met('Has crossed paths with Sam Okafor once around Ceremony Coffee Roasters. Has met the user in person once.'), 'They have crossed paths with Sam once around Ceremony Coffee Roasters. You have met in person once.')
  assert.equal(met('You and the user met in 2019.'), 'The two of you met in 2019.')
  assert.equal(met('You have never met the user. You are strangers.'), 'You have never met. You are strangers.')
  assert.equal(met('Roommates all through college.'), 'Roommates all through college.')
})

test('with nothing written, it says how close you start', () => {
  assert.equal(howYouMet({ history_together: '', relationship: 'friendship', starting_closeness: 1 }), 'Just met')
})
