import assert from 'node:assert/strict'
import { test } from 'node:test'
import { heardOf, movingOf, tintOf, weatherClass, weatherOn, weatherSoundOn, weatherWord, type Sky } from '../../src/features/conversation/weather.ts'
import { QUIET_AFTER_TYPING, typing } from '../../src/features/conversation/weatherSound.ts'

const at = (sky: Sky, more = {}) => ({ sky, indoors: false, evening: false, ...more })

test('a wet, white or grey sky tints the edges, and a clear evening; a plain day does not', () => {
  for (const sky of ['rain', 'storm', 'snow', 'fog', 'overcast'] as const) assert.equal(tintOf(at(sky)), sky)
  assert.equal(tintOf(at('clear')), null)
  assert.equal(tintOf(at('clear', { evening: true })), 'clear-evening')
  assert.equal(tintOf(at('cloudy', { evening: true })), null)
  assert.equal(tintOf(null), null)
})

test('indoors is marked, so it shows fainter', () => {
  assert.equal(weatherClass(at('rain')), 'weather-rain')
  assert.equal(weatherClass(at('rain', { indoors: true })), 'weather-rain weather-indoors')
  assert.equal(weatherClass(at('clear', { indoors: true })), '')
})

test('Retro IM says it in a word', () => {
  assert.equal(weatherWord(at('rain')), 'raining')
  assert.equal(weatherWord(at('cloudy')), '')
  assert.equal(weatherWord(undefined), '')
})

test('the weather shows unless it is turned off', () => {
  assert.equal(weatherOn(undefined), true)
  assert.equal(weatherOn({ show_weather: false }), false)
})

test('only rain, storms, snow and fog move, and only outdoors', () => {
  for (const sky of ['rain', 'storm', 'snow', 'fog'] as const) {
    assert.equal(movingOf(at(sky)), sky)
    assert.equal(movingOf(at(sky, { indoors: true })), null)
  }
  assert.equal(movingOf(at('overcast')), null)
  assert.equal(movingOf(at('clear', { evening: true })), null)
  assert.equal(movingOf(null), null)
})

test('sound is off until asked for, and off with the weather itself', () => {
  assert.equal(weatherSoundOn(undefined), false)
  assert.equal(weatherSoundOn({ show_weather: true }), false)
  assert.equal(weatherSoundOn({ show_weather: true, weather_sound: true }), true)
  assert.equal(weatherSoundOn({ show_weather: false, weather_sound: true }), false)
})

test('rain and storms are heard, snow is a little wind, and only a storm thunders', () => {
  assert.ok(heardOf(at('rain'))!.rain > 0)
  assert.deepEqual([heardOf(at('rain'))!.thunder, heardOf(at('storm'))!.thunder, heardOf(at('snow'))!.thunder], [false, true, false])
  assert.equal(heardOf(at('snow'))!.rain, 0)
  assert.equal(heardOf(at('rain', { indoors: true }))!.muffled, true)
  for (const sky of ['clear', 'cloudy', 'overcast', 'fog'] as const) assert.equal(heardOf(at(sky)), null)
  assert.equal(heardOf(null), null)
})

test('thunder waits while they are writing', () => {
  assert.equal(typing(1000, 1000 + QUIET_AFTER_TYPING - 1), true)
  assert.equal(typing(1000, 1000 + QUIET_AFTER_TYPING), false)
})
