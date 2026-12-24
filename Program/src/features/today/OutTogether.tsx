import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Footprints, Home, Hourglass, MapPin, Moon, Undo2, X } from 'lucide-react'
import { api } from '../../api'
import { Notice } from '../../components/Feedback'
import { WHERE_KEY } from '../conversation/whereText'
import { firstName } from '../character/panelText'
import { openWedding } from '../character/weddingText'
import { OUTING_STATES, TOGETHER_KEY, bigDayLine, meetLine, momentOdds, outingAnchor, onwardLine, outingNote, outingPlace, outingTitle, outingWhen, peopleLine, shown, timeText, tripDays, tripTitle, tripTravel, undoText, type Outing, type Trip } from './outingText'
import { useTogether } from './useTogether'
import { showOnToday } from './showOnToday'
import { storylineAnchor } from './storyText'
import { useFirstNames } from './theirName'

/** Plans with the user. The companion picked the places; the user can call them off (with Undo for the rest of the
 * day), send them somewhere else, or head home early (with Undo for a minute or two). */
export function OutTogether({ name }: { name: string }) {
  const client = useQueryClient()
  const data = useTogether()
  const [error, setError] = useState('')
  const outings = shown(data.data?.outings ?? [])
  if (!outings.length) return null
  const act = async (path: string) => {
    setError('')
    try { await api(path, {}) } catch (failure) { setError(failure instanceof Error ? failure.message : 'That did not work.') }
    void client.invalidateQueries({ queryKey: TOGETHER_KEY })
    void client.invalidateQueries({ queryKey: ['today'] })
    void client.invalidateQueries({ queryKey: WHERE_KEY })  // The chat strip: under way, or on longer.
  }
  return (
    <section className="today-section" aria-labelledby="together-heading">
      <h2 id="together-heading">Out together</h2>
      {error && <Notice tone="error">{error}</Notice>}
      <ul className="event-list together-list">
        {outings.map((outing) => <OutingItem key={outing.id} outing={outing} name={name} act={act} />)}
      </ul>
    </section>
  )
}

function OutingItem({ outing, name, act }: { outing: Outing; name: string; act: (path: string) => Promise<void> }) {
  const named = useFirstNames()
  const changed = undoText(outing)
  if (changed) return (
    <li className="together-item together-undo">
      <p><strong>{named(outingTitle(outing))}</strong> <span className="subtle">{changed}</span></p>
      <button type="button" className="text-button" onClick={() => void act(`/life/outings/${outing.id}/undo`)}><Undo2 aria-hidden="true" />Undo</button>
    </li>
  )
  const note = outingNote(outing, name)
  return (
    <li className="together-item" id={outingAnchor(outing.id)}>
      <div className="together-head">
        <strong>{named(outingTitle(outing))}</strong>
        <span className="badge">{OUTING_STATES[outing.state]}</span>
      </div>
      <p className="subtle">{outingWhen(outing, name)}{outingPlace(outing) && ` · ${outingPlace(outing)}`}{outing.place.kind !== 'family-home' && !outing.place.id.startsWith('~') && <> <a className="text-button show-on-map" href={`#map/${encodeURIComponent(outing.place.id)}`}>Show on map</a></>}</p>
      {peopleLine(outing.place, outing.state) && <p className="subtle">{peopleLine(outing.place, outing.state)}</p>}
      {bigDayLine(outing, firstName(name)) && <p className="subtle">{bigDayLine(outing, firstName(name))}</p>}
      {note && <p className="subtle">{note}</p>}
      <StorylineLine outing={outing} />
      <MeetLine outing={outing} />
      <NextLine outing={outing} act={act} />
      <SitterLine outing={outing} />
      <Moments outing={outing} />
      {outing.state === 'planned' && <Planned outing={outing} name={name} act={act} />}
      {outing.state === 'now' && <Now outing={outing} act={act} />}
    </li>
  )
}

/** A plan that came from a storyline the user is part of points back to it (Iris, 2026-11-18). */
function StorylineLine({ outing }: { outing: Outing }) {
  const id = outing.place.storyline
  if (!id) return null
  return <p className="subtle">Part of a storyline · <button type="button" className="text-button inline" onClick={() => showOnToday(storylineAnchor(id))}>See it</button></p>
}

/** How it plays out: no "Go there" step, they are simply there together when it starts, and the chat is the meeting. */
function MeetLine({ outing }: { outing: Outing }) {
  const line = meetLine(outing)
  if (!line) return null
  return <p className="subtle together-how">{line}{outing.state === 'now' && <> <a className="text-button inline" href="#conversation">Talk face to face</a></>}{outing.story && <> or <PlayInStory outing={outing} /></>}</p>
}

/** Under way somewhere the Story can go: play it there as a scene, at that place with those people
 * (companion/story_plans.py). The story goes there; the chat stays face to face too. */
function PlayInStory({ outing }: { outing: Outing }) {
  const client = useQueryClient()
  const play = async () => {
    try { await api('/story/plan', { outing_id: outing.id }) } catch { /* The Story says what is wrong when it opens. */ }
    void client.invalidateQueries({ queryKey: ['story'] })
    window.location.hash = '#story'
  }
  return <button type="button" className="text-button inline" onClick={() => void play()}>play it out in Story</button>
}

/** Moments when you're out (companion/life/out_moments.py): the small moments the world dropped in while they were
 * together, oldest first, each as the chat's scene line reads. With Hidden values > odds on, each opens to its odds. */
function Moments({ outing }: { outing: Outing }) {
  const named = useFirstNames()
  if (!outing.moments?.length || outing.state === 'cancelled') return null
  return (
    <ul className="plain-list together-moments" aria-label="Moments while you were together">
      {outing.moments.map((moment) => (
        <li key={moment.id}>
          <p className="subtle"><time dateTime={moment.at}>{timeText(moment.time)}</time> <em>{named(moment.text)}</em></p>
          {moment.odds !== undefined && (
            <details className="why-it-went">
              <summary>Why it went this way</summary>
              <p className="subtle">{momentOdds(moment)}</p>
            </details>
          )}
        </li>
      ))}
    </ul>
  )
}

/** An evening out with a child of yours at home: who is watching them that night (words only). */
function SitterLine({ outing }: { outing: Outing }) {
  if (!outing.sitter || outing.state === 'cancelled') return null
  return <p className="subtle">{outing.sitter.text}</p>
}

/** Somewhere else for the next place when they are about to move on, and Undo just after; Stay longer when their next hour is free; Head home, or Call it a night after a long day: your wedding, or a big day in their circle (not a funeral). */
function Now({ outing, act }: { outing: Outing; act: (path: string) => Promise<void> }) {
  const long = outing.activity === 'wedding' || (outing.activity === 'big-day' && !outing.place.quiet)
  return (
    <div className="together-actions">
      <BackButton outing={outing} act={act} />
      {outing.longer_ok && !outing.undo_move && !outing.scene?.back && <button type="button" className="text-button" onClick={() => void act(`/life/outings/${outing.id}/longer`)}><Hourglass aria-hidden="true" />Stay longer</button>}
      <button type="button" className="text-button" onClick={() => void act(`/life/outings/${outing.id}/home`)}>{long ? <><Moon aria-hidden="true" />Call it a night</> : <><Home aria-hidden="true" />Head home</>}</button>
    </div>
  )
}

/** Back where they were: just after they moved on to a second place by themselves (companion/life/onward.py), or just
 * after the chat took them somewhere (companion/life/scene_now.py), as on the chat strip. */
function BackButton({ outing, act }: { outing: Outing; act: (path: string) => Promise<void> }) {
  const [to, verb] = outing.undo_move ? [outing.came_from?.name, 'back'] : outing.scene?.back ? [outing.scene.to, 'scene-back'] : [undefined, '']
  if (!to) return null
  return <button type="button" className="text-button back-to" aria-label={`Back to ${to}`} onClick={() => void act(`/life/outings/${outing.id}/${verb}`)}><Undo2 aria-hidden="true" /><BackTo name={to} /></button>
}

/** Moving on to a second place: where next, with Somewhere else? at the end of the line it changes, or where they came from. */
function NextLine({ outing, act }: { outing: Outing; act: (path: string) => Promise<void> }) {
  const line = onwardLine(outing)
  if (!line) return null
  return <p className="subtle together-next">{line}{outing.next && <> <button type="button" className="text-button inline" onClick={() => void act(`/life/outings/${outing.id}/next`)}>Somewhere else?</button></>}</p>
}

/** "Back to Cinghiale": the place name gives way first on a narrow screen, "Back to" never does (Iris, 2026-11-03). */
export function BackTo({ name }: { name: string }) {
  return <span className="back-to-label">Back to <span className="back-to-place">{name}</span></span>
}

/** Go now when they are free before the time, call it off or somewhere else; the wedding is changed on its card on the Character page (companion/life/wedding.py),
 * and a big day is theirs, so the user can only say they can't make it (companion/life/big_days.py). */
function Planned({ outing, name, act }: { outing: Outing; name: string; act: (path: string) => Promise<void> }) {
  if (outing.activity === 'wedding') return (
    <p className="subtle">Planned with {firstName(name)}. <a className="text-button inline" href="#character" onClick={openWedding}>Change the plan</a></p>
  )
  if (outing.activity === 'big-day') return (
    <div className="together-actions">
      <button type="button" className="text-button" onClick={() => void act(`/life/outings/${outing.id}/cancel`)}><X aria-hidden="true" />Can't make it</button>
    </div>
  )
  return (
    <div className="together-actions">
      {outing.early && <button type="button" className="text-button" onClick={() => void act(`/life/outings/${outing.id}/now`)}><Footprints aria-hidden="true" />Go now</button>}
      {outing.activity !== 'dinner-in' && outing.activity !== 'meet-family' && <button type="button" className="text-button" onClick={() => void act(`/life/outings/${outing.id}/elsewhere`)}><MapPin aria-hidden="true" />Somewhere else</button>}
      <button type="button" className="text-button" onClick={() => void act(`/life/outings/${outing.id}/cancel`)}><X aria-hidden="true" />Call it off</button>
    </div>
  )
}

/** The companion's own trips: their life, so there is nothing to override. Weekend visits with the user across the
 * distance (companion/life/long_distance.py) sit among them, and those the user can call off before they start (with
 * Undo for a while after). */
export function Trips({ name }: { name: string }) {
  const client = useQueryClient()
  const [error, setError] = useState('')
  // Trips away together sit in the Now card and Coming up instead (AwayTogether.tsx).
  const trips = shown(useTogether().data?.trips ?? []).filter((trip) => trip.visit !== 'together')
  if (!trips.length) return null
  const act = async (path: string) => {
    setError('')
    try { await api(path, {}) } catch (failure) { setError(failure instanceof Error ? failure.message : 'That did not work.') }
    void client.invalidateQueries({ queryKey: TOGETHER_KEY })
    void client.invalidateQueries({ queryKey: ['today'] })
    void client.invalidateQueries({ queryKey: WHERE_KEY })
  }
  return (
    <section className="today-section" aria-labelledby="trips-heading">
      <h2 id="trips-heading">Trips</h2>
      {error && <Notice tone="error">{error}</Notice>}
      <ul className="event-list together-list">
        {trips.map((trip) => <TripItem key={trip.id} trip={trip} name={name} act={act} />)}
      </ul>
    </section>
  )
}

function TripItem({ trip, name, act }: { trip: Trip; name: string; act: (path: string) => Promise<void> }) {
  if (trip.state === 'cancelled') return (
    <li className="together-item together-undo">
      <p><strong>{tripTitle(trip, name)}</strong> <span className="subtle">Called off.</span></p>
      <button type="button" className="text-button" onClick={() => void act(`/life/trips/${trip.id}/undo`)}><Undo2 aria-hidden="true" />Undo</button>
    </li>
  )
  if (trip.home_undo) return (
    <li className="together-item together-undo">
      <p><strong>{tripTitle(trip, name.split(' ')[0])}</strong> <span className="subtle">Heading home early.</span></p>
      <button type="button" className="text-button" onClick={() => void act(`/life/trips/${trip.id}/stay`)}><Undo2 aria-hidden="true" />Undo</button>
    </li>
  )
  return (
    <li className="together-item">
      <div className="together-head">
        <strong>{tripTitle(trip, trip.visit === 'together' ? name.split(' ')[0] : name)}</strong>
        <span className="badge">{trip.state === 'now' ? (trip.visit ? 'Together now' : 'Away now') : OUTING_STATES[trip.state]}</span>
      </div>
      <p className="subtle">{tripMeta(trip, name)}</p>
      {trip.postcard_message_id && <p className="subtle">{name} sent you a postcard{trip.landmark ? ` of ${trip.landmark.name}` : ''}.</p>}
      <TripActions trip={trip} act={act} />
    </li>
  )
}

/** "Fri, Oct 16 – Sun, Oct 18 · By plane · Mira's share about $900". */
function tripMeta(trip: Trip, name: string): string {
  const travel = tripTravel(trip)
  const spends = trip.visit === 'together' ? `${name.split(' ')[0]}'s share about` : trip.visit ? `${name} spends about` : 'about'
  const cost = trip.cost_text ? ` · ${spends} ${trip.cost_text}` : ''
  return `${tripDays(trip)}${travel ? ` · ${travel}` : ''}${cost}`
}

/** A visit or trip together still to come: Somewhere else (a trip together) and Call it off; under way, a trip
 * together can end early with Head home. */
function TripActions({ trip, act }: { trip: Trip; act: (path: string) => Promise<void> }) {
  const together = trip.visit === 'together'
  if (trip.visit && trip.state === 'planned') return (
    <div className="together-actions">
      {together && <button type="button" className="text-button" onClick={() => void act(`/life/trips/${trip.id}/elsewhere`)}><MapPin aria-hidden="true" />Somewhere else</button>}
      <button type="button" className="text-button" onClick={() => void act(`/life/trips/${trip.id}/cancel`)}><X aria-hidden="true" />Call it off</button>
    </div>
  )
  if (!together || trip.state !== 'now' || trip.start_date === trip.end_date) return null
  return (
    <div className="together-actions">
      <button type="button" className="text-button" onClick={() => void act(`/life/trips/${trip.id}/home`)}><Home aria-hidden="true" />Head home</button>
    </div>
  )
}
