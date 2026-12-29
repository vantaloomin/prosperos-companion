import assert from 'node:assert/strict'
import { test } from 'node:test'
import { visitText } from '../../src/features/conversation/storyVisits.ts'
import { clockTime } from '../../src/when.ts'
import { againLabel, findLine, placeChoice, usualLine, usualWhen, usuallyText, whoIsThere, aroundText, barText, planParts, chapterWhen, comingAlong, companionLine, cutShort, goHome, goneFrom, homeChoice, latestLine, lineTime, numbered, openingAction, openingText, personLine, placeGroups, sceneTime, staysText, tellings, toldAgain, whereText, writingText, openingPlace, planText, leavePlan, stayLabel } from '../../src/features/story/storyText.ts'

test('the scene time is the city clock as written', () => {
  assert.equal(sceneTime('2026-10-06T09:05'), 'Tuesday, 9:05 AM')
  assert.equal(sceneTime('2026-10-06T00:30'), 'Tuesday, 12:30 AM')
  assert.equal(sceneTime('2026-10-06T21:40'), 'Tuesday, 9:40 PM')
})

test('a chapter says the day and hour it began, and a line the hour it was written', () => {
  assert.equal(chapterWhen('2026-11-26T20:06'), 'Thursday, November 26 · 8:06 PM')
  assert.equal(lineTime('2026-11-26T20:06'), '8:06 PM')
  assert.equal(lineTime('2026-11-26T23:58', '2026-11-26T20:06'), '11:58 PM')
  // Played past midnight, a line says which day it is by then.
  assert.equal(lineTime('2026-11-27T00:10', '2026-11-26T20:06'), 'Fri 12:10 AM')
})

test('chapters are numbered only once there is a second one, written or waiting', () => {
  assert.equal(numbered([{ number: 1 }], null), false)
  assert.equal(numbered([{ number: 1 }], { number: 2 }), true)
  assert.equal(numbered([{ number: 1 }, { number: 2 }], null), true)
  assert.equal(numbered([{ number: 7 }], null), true)  // Earlier chapters are further back than the page shows.
})

test('a finished visit reads as one line in their chat, on the clock its stamps are on', () => {
  const at = (day: number, hour: number, minute: number) => new Date(2026, 10, day, hour, minute).toISOString()
  const now = new Date(2026, 10, 16, 18, 0).getTime()
  const clock = (value: string) => clockTime(value, now)
  const visit = { place: 'Club Charles', from: at(16, 14, 6), until: at(16, 14, 31) }
  // The same half of the day is said once, at the end ("2:06 to 2:31 PM"); across noon each time says its own.
  const halves = (text: string) => (text.match(/[AP]M/gu) ?? []).length
  assert.ok(visitText(visit, now).startsWith('In Story at Club Charles · 2:06 to '))
  assert.ok(visitText(visit, now).endsWith(clock(visit.until)))
  assert.ok(halves(visitText(visit, now)) <= 1)
  const noon = { ...visit, from: at(16, 11, 50), until: at(16, 12, 20) }
  assert.equal(visitText(noon, now), `In Story at Club Charles · ${clock(noon.from)} to ${clock(noon.until)}`)
  assert.equal(visitText({ ...visit, from: visit.until }, now), `In Story at Club Charles · ${clock(visit.until)}`)
  // On another day it says the date first, as a stamp does.
  const earlier = { ...visit, from: at(12, 14, 6), until: at(12, 14, 31) }
  assert.ok(visitText(earlier, now).startsWith('In Story at Club Charles · Nov 12, 2:06 to '))
  assert.ok(clock(earlier.until).startsWith('Nov 12, '))
})

test('who is around reads as a sentence', () => {
  assert.equal(aroundText([]), 'Nobody you would notice is here.')
  assert.equal(aroundText([], true), "It's just you.")
  assert.equal(aroundText(['Mira'], true), 'Mira is here.')
  // At a companion's own home (companion/story_homes.py): they are in, or they are not.
  assert.equal(aroundText([], false, 'Mira'), "Mira isn't in.")
  assert.equal(aroundText(['Mira'], false, 'Mira'), 'Mira is here.')
  const atHome = { key: 'companion:m', id: 'm', name: 'Mira', main: true, here: false, doing: 'at home here, on their own time', city: 'Baltimore', place: { id: '~companion:m', name: "Mira's place", city_id: 'baltimore' }, plan: null }
  assert.equal(companionLine(atHome, 'Baltimore'), 'At home now')
  assert.equal(companionLine({ ...atHome, here: true }, 'Baltimore'), 'Here with you')
  // Someone on shift where the story is is working, whoever they are talking with.
  assert.equal(companionLine({ ...atHome, here: true, doing: 'at work here' }, 'Baltimore'), 'Working here')
  assert.equal(companionLine({ ...atHome, doing: 'at work here', place: { id: 'bar', name: 'Club Charles', city_id: 'baltimore' } }, 'Baltimore'), 'Now at Club Charles')
  assert.equal(aroundText(['the barista']), 'The barista is here.')
  assert.equal(aroundText(['the barista', 'a regular', 'a neighbor']), 'The barista, a regular and a neighbor are here.')
})

test('unnamed people who read the same are counted, not repeated', () => {
  const local = (hood: string) => `a local from ${hood}`
  assert.equal(aroundText(['the barista', local('Little Italy'), local('Little Italy'), local('Harbor East'), local('Little Italy'), local('Fells Point')]),
    'The barista, three locals from Little Italy, a local from Harbor East and a local from Fells Point are here.')
  assert.equal(aroundText([local('Canton'), local('Canton')]), 'Two locals from Canton are here.')
  assert.equal(aroundText(['a neighbor waiting for the bus', 'a neighbor waiting for the bus']), 'Two neighbors waiting for the bus are here.')
  assert.equal(aroundText(['the barista', 'the barista', 'the waitress', 'the waitress']), 'Two baristas and two waitresses are here.')
  assert.equal(aroundText(['Dana, the barista', 'Dana, the barista']), 'Dana, the barista and Dana, the barista are here.')
  // A role of several words takes the plural on its head noun, its last word.
  assert.equal(aroundText(["a head chef at Joe's", "a head chef at Joe's"]), "Two head chefs at Joe's are here.")
  assert.equal(aroundText(['a line cook', 'a line cook', 'a delivery man', 'a delivery man']), 'Two line cooks and two delivery men are here.')
})

test('places are grouped by neighborhood', () => {
  const place = (id: string, neighborhood: string) => ({ id, name: id, kind: 'cafe', neighborhood })
  assert.deepEqual(placeGroups([place('b', 'Canton'), place('a', 'Fells Point'), place('c', 'Canton')]).map(([hood, items]) => [hood, items.map((item) => item.id)]),
    [['Canton', ['b', 'c']], ['Fells Point', ['a']]])
})

test('going home is one press from anywhere, and the picker names your home once you are there', () => {
  const city = { id: 'baltimore', name: 'Baltimore', era: 'modern' }
  const home = { city_id: 'baltimore', place_id: '~you', name: 'Your home', here: false }
  // The picker lists their home only while the story is there, so it says where they are.
  assert.deepEqual(homeChoice({ home: { ...home, here: true } }), { id: '~you', name: 'Your home' })
  assert.equal(homeChoice({ home }), null)
  assert.equal(homeChoice({ home: null }), null)
  assert.deepEqual(goHome({ home }), { city_id: 'baltimore', place_id: '~you' })
  // Nowhere to go once they are home, or with no home in this world.
  assert.equal(goHome({ home: { ...home, here: true } }), null)
  assert.equal(goHome({ home: null }), null)
  const place = { id: '~you', name: 'Your home', kind: 'home', neighborhood: 'Canton', home: true }
  assert.equal(whereText({ city, place }), 'Your home, Canton, Baltimore')
  assert.equal(whereText({ city, place: { ...place, neighborhood: '' } }), 'Your home, Baltimore')
})

test('a person met says how often and where they are now', () => {
  const person = { key: 'k', name: 'Dana Kim', first: 'Dana', here: false, usual: null, role: 'barista', city: 'Baltimore', meetings: 3, last_met_at: '', notes: [],
    doing: 'working as the barista', place: { id: 'p', name: 'The Daily Grind', city_id: 'baltimore' } }
  assert.equal(personLine(person), 'Met 3 times · now working as the barista at The Daily Grind')
  assert.equal(personLine({ ...person, meetings: 1, doing: 'at home', place: null }), 'Met once · now at home')
  // Someone who said yes when the user asked them out.
  assert.equal(personLine({ ...person, meetings: 1, matched: true, doing: 'at home', place: null }), 'Met once · said yes · now at home')
  assert.equal(personLine({ ...person, doing: 'at their usual spot at The Daily Grind' }), 'Met 3 times · now at their usual spot at The Daily Grind')
})

test('a story not begun says what it is in one line', () => {
  assert.equal(openingText({ city: { name: 'Grandport' } }), 'Your own story in Grandport, told by a narrator.')
})

test('a companion in the scene is named first among who is around', () => {
  assert.equal(aroundText(['Mira']), 'Mira is here.')
  assert.equal(aroundText(['Mira', 'the barista']), 'Mira and the barista are here.')
})

test('the first open names the companion and finds them when the story can go to them', () => {
  const scene = { city: { name: 'Baltimore' } }
  const mira = { key: 'companion:1', id: '1', name: 'Mira', main: true, here: false, doing: 'at work here', city: 'Baltimore',
    place: { id: 'club-charles', name: 'Club Charles', city_id: 'baltimore' }, plan: null }
  assert.equal(openingText(scene), 'Your own story in Baltimore, told by a narrator.')
  assert.deepEqual(openingAction(), { label: 'Look around', line: 'I look around.', find: null })
  assert.equal(openingText(scene, mira), 'Play out a scene with Mira, anywhere in Baltimore.')
  assert.deepEqual(openingAction(mira), { label: 'Find Mira', line: 'I look around for Mira.', find: 'companion:1' })
  // Already where the story is: nobody to look for. The scene's own line says they are here, and the button has
  // the narrator open the scene, as with a plan.
  assert.equal(openingText(scene, { ...mira, here: true }), '')
  assert.deepEqual(openingAction({ ...mira, here: true }), { label: 'Start the scene', line: '', find: null, begin: true })
  // At home or asleep: the story is still there to play, and the line says why they are not in it.
  const home = { ...mira, place: null, doing: '' }
  assert.equal(openingText(scene, home), "Play out a scene anywhere in Baltimore. Mira isn't out right now.")
  assert.deepEqual(openingAction(home), { label: 'Look around', line: 'I look around.', find: null })
})

test('a plan under way opens as a scene the two are already in', () => {
  const plan = { outing_id: 'o1', companion_id: '1', name: 'Mira', what: 'dinner', until: '21:00', place: 'Lupa', storyline: false, people: [] }
  const mira = { key: 'companion:1', id: '1', name: 'Mira', main: true, here: false, doing: '', city: 'Baltimore',
    place: { id: 'lupa', name: 'Lupa', city_id: 'baltimore' }, plan }
  const scene = { city: { name: 'Baltimore' }, plan: null }
  // The story is somewhere else: the first open offers to go to the plan.
  assert.equal(openingText(scene, mira), 'You and Mira are at Lupa now, for dinner.')
  assert.deepEqual(openingAction(mira), { label: 'Go to Lupa', line: '', find: 'companion:1' })
  assert.equal(companionLine(mira, 'Baltimore'), 'At Lupa for dinner with you')
  // The story is where the plan is: it says so, and starts with the two of them there.
  assert.match(planText(plan), /^Here with Mira for dinner, until 9:00.PM\.$/)
  // Its button ends it in the words their chat uses: a wedding or a long big day is a night to call.
  assert.equal(leavePlan({ ...plan, long: false }), 'Head home')
  assert.equal(leavePlan({ long: true }), 'Call it a night')
  assert.equal(openingText({ ...scene, plan }, { ...mira, here: true }), '')
  assert.deepEqual(openingAction({ ...mira, here: true }, plan), { label: 'Start the scene', line: '', find: null, begin: true })
  assert.equal(companionLine({ ...mira, here: true }, 'Baltimore'), 'Here with you for dinner')
  // The opening shows under the lines that say who came, until something is said; without a plan, above an empty story.
  const row = (role: 'user' | 'narrator' | 'scene' | 'cast') => ({ role })
  assert.equal(openingPlace({ scene: { plan }, messages: [row('user'), row('narrator'), row('scene'), row('cast')] }), 'bottom')
  assert.equal(openingPlace({ scene: { plan }, messages: [row('scene'), row('cast'), row('user')] }), null)
  assert.equal(openingPlace({ scene: { plan: null }, messages: [row('scene')] }), 'top')
  assert.equal(openingPlace({ scene: { plan: null }, messages: [row('scene'), row('user')] }), null)
})

test('a companion in the people list says where they are now', () => {
  const mira = { key: 'companion:1', id: '1', name: 'Mira', main: true, here: false, doing: '', city: 'Baltimore',
    place: { id: 'club-charles', name: 'Club Charles', city_id: 'baltimore' }, plan: null }
  assert.equal(companionLine({ ...mira, here: true }, 'Baltimore'), 'Here with you')
  assert.equal(companionLine(mira, 'Baltimore'), 'Now at Club Charles')
  assert.equal(companionLine(mira, 'New York'), 'Now at Club Charles, Baltimore')
  assert.equal(companionLine({ ...mira, place: null }, 'Baltimore'), 'Not out right now')
  assert.equal(companionLine({ ...mira, place: null, asleep: true }, 'Baltimore'), 'Asleep')
})

test('while a line waits, the narrator writes first and then each companion in the scene answers', () => {
  const row = (id: string, role: 'user' | 'narrator' | 'companion', extra: object = {}) => ({ id, seq: 1, role, text: '', reply_to: null,
    status: 'complete' as const, error: null, city_id: 'b', place_id: 'p', created_at: '', client_id: null, speaker: null, name: null, chapter: 1, local_time: '2026-10-06T09:05', there: [], ...extra })
  const cast = [{ id: '1', name: 'Mira' }]
  assert.equal(writingText([], 'c1', cast), 'The narrator is writing…')
  const sent = row('u1', 'user', { client_id: 'c1' })
  assert.equal(writingText([sent], 'c1', cast), 'The narrator is writing…')
  const told = row('n1', 'narrator', { reply_to: 'u1' })
  assert.equal(writingText([sent, told], 'c1', cast), 'Mira is answering…')
  assert.equal(writingText([sent, told], 'c1', []), 'The narrator is writing…')
  assert.equal(writingText([sent, told, row('m1', 'companion', { reply_to: 'u1', speaker: '1', name: 'Mira' })], 'c1', cast), 'The narrator is writing…')
})

test('the line that says a companion has gone offers their chat, and no other line does', () => {
  assert.equal(goneFrom({ role: 'cast', text: 'Mira has gone.', speaker: 'c1', name: 'Mira' }), 'c1')
  assert.equal(goneFrom({ role: 'cast', text: 'Mira is here.', speaker: 'c1', name: 'Mira' }), null)
  assert.equal(goneFrom({ role: 'cast', text: 'Rosa says yes.', speaker: null, name: null }), null)
  assert.equal(goneFrom({ role: 'narrator', text: 'Mira has gone.', speaker: null, name: null }), null)
  // Parting ways is the user's own choice, and the two are apart again all the same.
  assert.equal(goneFrom({ role: 'cast', text: 'You and Mira part ways.', speaker: 'c1', name: 'Mira' }), 'c1')
  assert.equal(goneFrom({ role: 'cast', text: 'Mira goes back to work.', speaker: 'c1', name: 'Mira' }), 'c1')
})

test('who comes along is the app\'s pick until the user ticks otherwise, and nobody at work is asked', () => {
  const home = { city_id: 'baltimore', place_id: '~companion:c1', name: "Mira's place" }
  const withYou = [{ id: 'c1', name: 'Mira', coming: true, working: false, home }, { id: 'c2', name: 'Sett', coming: false, working: false, home: null },
    { id: 'c3', name: 'Aphelios', coming: false, working: true, home: null }]
  assert.deepEqual(comingAlong(withYou, {}).map((item) => [item.name, item.ticked]), [['Mira', true], ['Sett', false]])
  assert.deepEqual(comingAlong(withYou, { c1: false, c2: true }).map((item) => item.ticked), [false, true])
  assert.deepEqual(comingAlong(undefined, {}), [])
  assert.equal(staysText(withYou), 'Aphelios is working and stays here.')
  assert.equal(staysText([...withYou, { ...withYou[2], id: 'c4', name: 'Sam' }]), 'Aphelios and Sam are working and stay here.')
  assert.equal(staysText(withYou.slice(0, 2)), '')
})

test('only the latest line can be told again or changed, until the story goes on', () => {
  const row = (id: string, role: string, reply_to: string | null = null, status = 'complete') =>
    ({ id, seq: 0, role, text: id, reply_to, status, error: null, city_id: 'c', place_id: 'p', created_at: '', client_id: null, speaker: null, name: null }) as never
  const told = [row('u1', 'user'), row('n1', 'narrator', 'u1'), row('u2', 'user'), row('n2', 'narrator', 'u2'), row('m2', 'companion', 'u2')]
  assert.equal(latestLine([])?.id, undefined)
  assert.equal(latestLine(told)?.id, 'u2')
  assert.equal(againLabel(told, told[2]), 'Another reply')
  // A line still waiting for any reply, or with one that failed, is tried again: only what is missing is written.
  assert.equal(latestLine(told.slice(0, 3))?.id, 'u2')
  assert.equal(againLabel(told.slice(0, 3), told[2]), 'Try again')
  const failed = [...told.slice(0, 4), row('m2', 'companion', 'u2', 'failed')]
  assert.equal(againLabel(failed, failed[2]), 'Try again')
  assert.deepEqual(toldAgain(failed, failed[2]).map((item: { id: string }) => item.id), ['u1', 'n1', 'u2', 'n2'])
  // Told again, every reply goes at once; edited, the line shows its new words.
  assert.deepEqual(toldAgain(told, told[2]).map((item: { id: string }) => item.id), ['u1', 'n1', 'u2'])
  assert.deepEqual(toldAgain(failed, failed[2], 'new').map((item: { text: string }) => item.text), ['u1', 'n1', 'new'])
  // Once the story has gone somewhere else, the line is part of what happened.
  assert.equal(latestLine([...told, row('s', 'scene')]), null)
})

test('the pager shows once the latest reply has been told more than once', () => {
  const line = (versions?: number, version?: number) => ({ id: 'u', role: 'user', versions, version }) as never
  assert.equal(tellings(line()), null)
  assert.equal(tellings(line(1, 0)), null)
  assert.deepEqual(tellings(line(3, 1)), [1, 3])
})

test('a reply cut short at the reply limit says so beside Another reply, naming whose unless it is the last', () => {
  const row = (id: string, role: string, reply_to: string | null = null, cut = false, name: string | null = null) =>
    ({ id, seq: 0, role, text: id, reply_to, status: 'complete', error: null, city_id: 'c', place_id: 'p', created_at: '', client_id: null, speaker: null, name, cut }) as never
  const line = row('u1', 'user')
  assert.equal(cutShort([line, row('n1', 'narrator', 'u1')], line), null)
  assert.equal(cutShort([line, row('n1', 'narrator', 'u1', true)], line), 'Cut short at the')
  assert.equal(cutShort([line, row('n1', 'narrator', 'u1'), row('m1', 'companion', 'u1', true, 'Mira')], line), 'Cut short at the')
  // The narrator was cut and Mira answered after: the line names whose reply it was.
  assert.equal(cutShort([line, row('n1', 'narrator', 'u1', true), row('m1', 'companion', 'u1', false, 'Mira')], line), "The narrator's reply was cut short at the")
  assert.equal(cutShort([line, row('n1', 'narrator', 'u1'), row('m1', 'companion', 'u1', true, 'Mira'), row('k1', 'companion', 'u1', false, 'Kenji')], line), "Mira's line was cut short at the")
  assert.equal(cutShort([line, row('n1', 'narrator', 'u1', true), row('m1', 'companion', 'u1', true, 'Mira')], line), 'Cut short at the')
  // A note that someone came or went is no reply.
  assert.equal(cutShort([line, row('n1', 'narrator', 'u1', true), row('c1', 'cast', 'u1')], line), 'Cut short at the')
})

test('a reply of the Story can be kept as a shared moment with whoever was there', async () => {
  const { momentRequest, keptText } = await import('../../src/features/story/storyText.ts')
  const companions = [{ id: 'c1', name: 'Mira' }, { id: 'c2', name: 'Sam' }]
  const mira = companions[0], sam = companions[1]
  const line = { role: 'companion' as const, speaker: 'c2', text: 'Sam laughs. "Stay."', local_time: '2026-12-11T17:39:00', there: ['c2', 'c1'] }
  // A companion's own line is theirs, whoever is open in Chat, on the day it was said once that is not today.
  assert.deepEqual(momentRequest(line, companions, '2026-12-14'), { text: line.text, there: [sam, mira], picked: ['c2'], on: '2026-12-11' })
  // The narrator's telling is everyone's who was there.
  const told = { ...line, role: 'narrator' as const, speaker: null, there: ['c1', 'c2'] }
  assert.deepEqual(momentRequest(told, companions, '2026-12-11'), { text: line.text, there: [mira, sam], picked: ['c1', 'c2'], on: '' })
  // Nobody there, or only someone who is no longer a companion: nobody to keep it with. Nor the user's or the app's lines.
  assert.equal(momentRequest({ ...told, there: [] }, companions, '2026-12-14'), null)
  assert.equal(momentRequest(line, [mira], '2026-12-14'), null)
  assert.equal(momentRequest({ ...line, role: 'cast' }, companions, '2026-12-14'), null)
  assert.equal(momentRequest({ ...line, role: 'user', speaker: null }, companions, '2026-12-14'), null)
  assert.equal(keptText(['Mira', 'Sam']), 'Mira and Sam will remember this.')
})

test('the place picker says who is at a place before the user goes there', () => {
  assert.equal(whoIsThere(undefined), '')
  assert.equal(whoIsThere({ names: [], others: 1 }), '1 person')
  assert.equal(whoIsThere({ names: [], others: 4 }), '4 people')
  assert.equal(whoIsThere({ names: ['Kindred'], others: 0 }), 'Kindred')
  assert.equal(whoIsThere({ names: ['Kindred'], others: 3 }), 'Kindred and 3 others')
  assert.equal(whoIsThere({ names: ['Kindred'], others: 1 }), 'Kindred and 1 other')
  assert.equal(whoIsThere({ names: ['Ahri', 'Kindred'], others: 0 }), 'Ahri and Kindred')
  assert.equal(whoIsThere({ names: ['Ahri', 'Kindred'], others: 1 }), 'Ahri and 2 others')
  const glade = { name: 'The Blossom Glade', kind: 'garden' }
  assert.equal(placeChoice(glade), 'The Blossom Glade (garden)')
  assert.equal(placeChoice(glade, { names: ['Kindred'], others: 3 }), 'The Blossom Glade (garden) · Kindred and 3 others')
})

test('someone to look for says where they are now, or when they usually are', () => {
  const usual = { place: 'The Scarred Wall', days: [0, 2, 4, 5, 6], start: '21:00', end: '23:30' }
  assert.match(usualWhen(usual), /^Mon, Wed and Fri–Sun, 9:00\sPM\u2060–\u206011:30\sPM$/)
  assert.match(usualWhen({ ...usual, days: [0, 1, 2, 3, 4, 5, 6] }), /^every day, /)
  assert.match(usualWhen({ ...usual, days: [5, 6] }), /^Sat and Sun, /)
  const away = { key: 'k', name: 'Lee Sin', first: 'Lee', role: 'Blind monk', doing: 'at home', place: null, usual }
  assert.equal(findLine(away), 'Now at home')
  assert.match(usualLine(away), /^Usually at The Scarred Wall Mon, Wed and Fri–Sun, /)
  const out = { ...away, place: { id: 'p', name: 'Hirana Monastery', city_id: 'c' } }
  assert.equal(findLine(out), 'Now at Hirana Monastery')
  assert.equal(usualLine(out), '')
  assert.equal(usualLine({ ...away, here: true }), '')
  assert.match(usuallyText([{ name: 'Nocturne', usual }])[0], /^Nocturne is usually here Mon, Wed and Fri–Sun, /)
  assert.deepEqual(usuallyText(undefined), [])
})

test('the line that says where the story has just gone offers the way back, and no other line does', () => {
  const stay = { line: 'm9', name: "Sett's place", home: false }
  assert.equal(stayLabel({ id: 'm9' }, stay), "Stay at Sett's place")
  assert.equal(stayLabel({ id: 'm9' }, { line: 'm9', name: 'Your home', home: true }), 'Stay at home')
  assert.equal(stayLabel({ id: 'm3' }, stay), null)
  assert.equal(stayLabel({ id: 'm9' }, null), null)
})

test('the bar says now in one line, with who is here first on a phone', () => {
  const place = { id: 'x', name: "Jennifer's place", kind: 'home', neighborhood: 'Station North' }
  const scene = { local_time: '2026-12-24T11:15', weather_brief: 'Overcast, high 42°F', plan: null, around: ['Jennifer'], place }
  assert.equal(barText(scene, false), 'Thu 11:15 AM · Overcast, high 42°F · Jennifer is here')
  assert.equal(barText(scene, true), 'Jennifer is here · Thu 11:15 AM · Overcast, high 42°F')
  const plan = { outing_id: 'o', companion_id: 'c', name: 'Mira', what: 'dinner', until: '21:00', place: 'Lupa', storyline: false, people: [] }
  assert.equal(barText({ ...scene, weather_brief: '', plan }, false).replace(/\u00a0|\u202f/g, ' '), 'Dinner with Mira until 9 PM · Thu 11:15 AM')
  assert.deepEqual(planParts(plan).map((part) => part.replace(/\u00a0|\u202f/g, ' ')), ['Dinner with Mira', 'until 9 PM'])
})
