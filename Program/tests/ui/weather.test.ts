import assert from 'node:assert/strict'
import { test } from 'node:test'
import { movingOf, tintOf, weatherClass, weatherOn, weatherWord, type Sky } from '../../src/features/conversation/weather.ts'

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
