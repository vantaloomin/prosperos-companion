import test from 'node:test'
import assert from 'node:assert/strict'
import { foundDiet } from '../../src/features/worlds/personaFoodText.ts'

test('the diet picker opens on what the app read, saying where', () => {
  assert.equal(foundDiet({ diet: '', avoids: [], source: '' }), 'Not said')
  assert.equal(foundDiet({ diet: '', avoids: ['nuts'], source: 'about' }), 'Not said')
  assert.equal(foundDiet({ diet: 'carnivore', avoids: [], source: 'about' }), 'As About you says (Only animal products)')
  assert.equal(foundDiet({ diet: 'vegan', avoids: [], source: 'chat' }), 'As you said in chat (Vegan)')
})
