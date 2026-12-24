import assert from 'node:assert/strict'
import { test } from 'node:test'
import { joinLine } from '../../src/features/conversation/draft.ts'
import { joinHint, byHood, dropByFound, dropByHint, dropByLines, dropByNote, historyLine, listTag, mainPin, suggestHint, suggestion, type CityMapData, type MapPlace } from '../../src/features/map/mapText.ts'
import { PIN_SHAPES } from '../../src/features/map/pins.ts'
import { drawn, inside, labels, pathOf } from '../../src/features/map/drawn.ts'

const place = (id: string, hood: string, pins: MapPlace['pins'] = []): MapPlace => ({
  id, name: id, kind: 'cafe', hood: hood === 'a' ? 'Alder' : 'Birch', hood_id: hood, lat: 0, lon: 0, approx: true, pins, spots: [], history: [], regulars: [],
})

test('a place shows its most telling pin', () => {
  assert.equal(mainPin({ pins: ['recent', 'usual'] }), 'usual')
  assert.equal(mainPin({ pins: ['recent', 'scene'] }), 'scene')
  assert.equal(mainPin({ pins: [] }), 'place')
})

test('dropping by says what going unannounced means', () => {
  assert.equal(dropByHint('Sett', false), "You go over without asking. Sett might not be home; if they are, you'll be there together.")
  assert.equal(dropByHint('Sett', true), "Sett keeps working while you're there, so it's a short visit.")
  assert.match(dropByNote({ ok: true, note: '', shift_until: '23:00' }, 'Sett', true), /^Sett works here\. On shift now until 11:00\u00a0PM\.$/)
  assert.equal(dropByNote({ ok: false, note: '', shift_until: null }, 'Sett', true), "Sett works here. They're not on shift right now.")
  assert.equal(dropByNote({ ok: false, note: "You're with Sett right now.", shift_until: null }, 'Sett', false), "You're with Sett right now.")
  assert.equal(dropByNote({ ok: true, note: '' }, 'Sett', false), '')
  // Off: the reason under the disabled button; found: the result in place of the hint.
  assert.deepEqual(dropByLines({ ok: false, note: '', shift_until: null }, 'Sett', true, ''), { state: '', under: "Sett works here. They're not on shift right now." })
  assert.deepEqual(dropByLines({ ok: true, note: '' }, 'Sett', false, ''), { state: '', under: '' })
  assert.deepEqual(dropByLines({ ok: true, note: '' }, 'Sett', false, "Nobody's home."), { state: '', under: "Nobody's home." })
  assert.match(dropByFound({ result: 'nobody', text: '', reason: { why: 'busy', label: 'work', until: '23:00' } }, 'Sett'), /^Nobody's home\. Sett is at work until 11:00\u00a0PM\.$/)
  assert.equal(dropByFound({ result: 'asleep', text: 'No answer. The lights are off; Sett is asleep.' }, 'Sett'), 'No answer. The lights are off; Sett is asleep.')
})

test('history, suggestions and the list read plainly', () => {
  assert.equal(historyLine({ summary: 'Coffee after work.', at: '2026-10-06T22:00:00Z' }, 'UTC'), 'Coffee after work. · Tue')
  assert.equal(suggestion({ name: 'Blue Moon', kind: 'cafe' }), 'Want to go to Blue Moon this weekend?')
  assert.equal(suggestion({ id: '~you', name: 'Your home', kind: 'home' }), 'Want to come over to my place?')
  assert.equal(suggestion({ name: 'The Owl', kind: 'bar' }), 'Want to go to The Owl one night this week?')
  assert.deepEqual(byHood([place('z', 'a'), place('y', 'b'), place('x', 'a', ['usual'])]).map(([hood, items]) => [hood, items.map((item) => item.id)]),
    [['Alder', ['x', 'z']], ['Birch', ['y']]])
})

const city = (water: CityMapData['water'] = []): CityMapData => ({
  city: { id: 'c', name: 'C', lat: 40, lon: -70, real: false }, water,
  hoods: [{ id: 'a', name: 'Alder', lat: 40, lon: -70, next: ['b'] }, { id: 'b', name: 'Birch', lat: 40.0001, lon: -70.0001, next: ['a'] },
    { id: 'c', name: 'Cedar', lat: 40.01, lon: -69.99, next: ['b'] }],
  places: [place('p1', 'a'), place('p2', 'a'), place('p3', 'b'), place('p4', 'c', ['home'])],
})

test('the drawn map gives each neighbourhood its own ground, with its places on its streets', () => {
  const map = drawn(city())
  assert.equal(map.districts.length, 3)
  for (const district of map.districts) {
    assert.ok(district.outline.length >= 3)
    assert.ok(inside({ x: district.x, y: district.y }, district.outline))
    for (const spot of district.places) assert.ok(inside(spot, district.outline), `${spot.place.id} sits inside ${district.name}`)
    for (const point of district.outline) assert.ok(point.x >= 0 && point.y >= 0 && point.x <= map.width && point.y <= map.height)
  }
  assert.equal(map.districts[0].places.length, 2)
  // Main roads join districts that share a border, so every neighbourhood is on one.
  for (const district of map.districts) assert.ok(map.roads.some((road) => road.id.split('|').includes(district.id)), district.name)
})

test('neighbourhoods on the drawn map never share ground', () => {
  const { districts } = drawn(city())
  for (const one of districts) for (const other of districts) if (one !== other) assert.ok(!inside({ x: one.x, y: one.y }, other.outline))
})

test('the drawn map is the same every time, and draws the water the city names', () => {
  const water = [{ kind: 'sea' as const, name: 'Grey Sea', side: 'south' as const, points: [], width_km: 0.3 },
    { kind: 'river' as const, name: 'Ash', side: null, points: [[40.008, -70.002], [40.004, -69.995], [40.0, -69.99]] as [number, number][], width_km: 0.2 }]
  const [first, second] = [drawn(city(water)), drawn(city(water))]
  assert.deepEqual(first, second)
  assert.ok(first.height > drawn(city()).height, 'room for the sea')
  assert.deepEqual(first.water.map((item) => [item.kind, item.name]), [['sea', 'Grey Sea'], ['river', 'Ash']])
  assert.match(pathOf(first.water[1].path, false, true), /^M-?[\d.]+ -?[\d.]+C/)
})

test('names on the drawn map do not run into each other or into neighbourhood names', () => {
  const crowded = city([{ kind: 'river', name: 'The Long Winding River', side: null, width_km: 0.05, points: [[40, -70.002], [40.005, -69.995], [40.01, -69.99]] }])
  crowded.places = Array.from({ length: 30 }, (_, index) => ({ ...place(`p${index}`, index % 2 ? 'a' : 'b', [index % 3 ? 'usual' : 'recent']), name: `A rather long place name ${index}` }))
  const map = drawn(crowded)
  const laid = labels(map)
  const badges = map.districts.flatMap((district) => district.places)
  for (const name of laid.filter((label) => label.kind === 'district')) {
    const half = (name.text.length * 8) / 2
    assert.ok(badges.every((pin) => name.y + 1 <= pin.y - 13 || name.y - 9 >= pin.y + 13 || Math.abs(name.x - pin.x) >= half + 13), `no pin sits on ${name.text}`)
  }
  const box = (label: (typeof laid)[number]) => {
    const width = label.text.length * 6.8, left = label.anchor === 'start' ? label.x : label.anchor === 'end' ? label.x - width : label.x - width / 2
    return { left, right: left + width, top: label.y - 11, bottom: label.y + 2 }
  }
  const shown = laid.filter((label) => label.shown)
  shown.forEach((a, index) => shown.slice(index + 1).forEach((b) => {
    const one = box(a), two = box(b)
    assert.ok(one.right <= two.left || two.right <= one.left || one.bottom <= two.top || two.bottom <= one.top, `${a.text} clears ${b.text}`)
  }))
  assert.deepEqual(laid.filter((label) => label.kind === 'district').map((label) => label.shown), [true, true, true])
  assert.ok(laid.some((label) => label.kind === 'place' && label.shown && label.anchor !== 'start'), 'a name in the way moves to the other side of its pin')
  assert.ok(laid.some((label) => !label.shown), 'a name with no room is left off')
  assert.deepEqual(labels(drawn(crowded)), laid)
})

test('a pin on a neighbourhood name moves the name straight up or down, never off the map', () => {
  const map = drawn(city())
  const alder = map.districts[0]
  Object.assign(alder.places[0], { x: alder.label.x, y: alder.label.y })
  alder.places[0].place.pins = ['usual']
  const name = labels(map).find((label) => label.key === `${alder.id}-label`)!
  assert.equal(name.shown, true)
  assert.equal(name.x, alder.label.x)
  assert.ok(Math.abs(name.y - (alder.label.y + 4)) >= 14, 'the name moved off the pin')
  const pin = alder.places[0], half = (name.text.length * 7.4) / 2
  assert.ok(name.y + 1 <= pin.y - 11 || name.y - 9 >= pin.y + 11 || Math.abs(name.x - pin.x) >= half + 11, 'the pin no longer covers the name')
})

test("the same city lays out the same whoever's map it is and whoever lives where", () => {
  const plain = drawn(city())
  const homes = city()
  homes.places = [{ ...place('~home', 'a', ['home']), kind: 'home' }, { ...place('~you', 'b', ['yours']), kind: 'home' },
    ...[1, 2, 3, 4, 5, 6].map((index) => ({ ...place(`~circle:${index}`, 'a', ['known']), kind: 'home' })), ...homes.places]
  const lived = drawn(homes)
  assert.deepEqual(lived.districts.map(({ id, x, y }) => ({ id, x, y })), plain.districts.map(({ id, x, y }) => ({ id, x, y })))
  assert.deepEqual(lived.districts.map((district) => district.streets), plain.districts.map((district) => district.streets))
  // The city's own places keep their corners; the homes take the next ones, each its own.
  const at = (map: typeof plain) => new Map(map.districts.flatMap((district) => district.places).map((spot) => [spot.place.id, `${spot.x},${spot.y}`]))
  const before = at(plain), after = at(lived)
  for (const [id, spot] of before) assert.equal(after.get(id), spot)
  assert.equal(new Set(after.values()).size, after.size)
  assert.equal(mainPin({ pins: ['known'] }), 'known')
  assert.equal(mainPin({ pins: ['yours'] }), 'yours')
})

test('the invite button says what happens next', () => {
  assert.equal(suggestHint('Sett'), "This puts an invite to Sett in your chat. If they say yes, it goes on Today. When it's time, you'll be there together. No need to go anywhere.")
})

test('an invitation to where the story is says where, and asks for after work while they are on shift', () => {
  assert.equal(joinLine('Lupa', false, false), "I'm at Lupa. Want to come join me?")
  assert.equal(joinLine('Lupa', false, true), "I'm at Lupa. Want to come join me when you're done with work?")
  assert.equal(joinLine('Your home', true, true), "Want to come over to my place when you're done with work?")
  assert.match(joinHint('Sett', true), /at work/)
})

test('the List names a kind only where the name does not', () => {
  assert.equal(listTag({ ...place('p', 'a', ['usual']), name: 'Middle Branch Park', kind: 'park' }), 'Their usual places')
  assert.equal(listTag({ ...place('p', 'a', ['usual']), name: 'Blue Moon', kind: 'cafe' }), 'cafe · Their usual places')
  assert.equal(listTag({ ...place('p', 'a'), name: 'Spark', kind: 'park' }), 'park')
  assert.equal(listTag({ ...place('~circle:1', 'a', ['known']), name: 'Rui', relation: "Sett's friend" }), "Sett's friend")
})

test('no two pins that mean different things share a shape, but for your home and theirs, and the plain dots', () => {
  const shapes = (['home', 'known', 'work', 'usual', 'scene', 'recent'] as const).map((pin) => PIN_SHAPES[pin])
  assert.equal(new Set(shapes).size, shapes.length)
})
