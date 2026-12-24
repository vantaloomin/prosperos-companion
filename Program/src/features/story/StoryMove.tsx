import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Home } from 'lucide-react'
import { api } from '../../api'
import type { CitySummary, StoryScene } from '../../types'
import { CityOptions } from '../world/CityOptions'
import { comingAlong, goHome, homeChoice, placeChoice, placeGroups, staysText } from './storyText'
import { useStoryAround } from './useStoryAround'

export type MoveTo = { city_id: string; place_id?: string; coming?: string[] }
interface GoProps { scene: StoryScene; onDone: () => void; onMove: (body: MoveTo) => Promise<void> }

/** Going somewhere else: home in one press, first and apart (Iris, 2026-11-26), then a city and a place in it. The
 * story also follows what the user writes (companion/life/scene_now.py). While the user is with someone, one row
 * says who comes along: the app's pick, which a tick changes, and each one who is coming has their own home beside
 * Go home (companion/story_partings.py; Iris, 2026-12-09). With nobody along the form is as it was. */
export function GoElsewhere({ scene, onDone, onMove }: GoProps) {
  const cities = useQuery({ queryKey: ['world-cities'], queryFn: () => api<CitySummary[]>('/world/cities') })
  const [place, setPlace] = useState(scene.place.id)
  const [changed, setChanged] = useState<Record<string, boolean>>({})
  const home = goHome(scene)
  const along = comingAlong(scene.with_you, changed)
  const stays = staysText(scene.with_you)
  const theirs = along.filter((item) => item.ticked && item.home)
  // Who comes is said only when there is someone to say it of: any other move is the app's pick.
  const go = (to: { city_id: string; place_id?: string }) => void onMove(along.length ? { ...to, coming: along.filter((item) => item.ticked).map((item) => item.id) } : to).then(onDone)
  return (
    <div className="story-go form-actions">
      {!!along.length && <div className="story-coming" role="group" aria-labelledby="story-coming-label">
        <span id="story-coming-label">Coming with you:</span>
        {along.map((item) => <label key={item.id}><input type="checkbox" checked={item.ticked} onChange={(event) => setChanged({ ...changed, [item.id]: event.target.checked })} /> {item.name}</label>)}
      </div>}
      {stays && <p className="story-stays subtle">{stays}</p>}
      {(home || !!theirs.length) && <div className="story-go-home">
        {home && <button type="button" className="button" onClick={() => go(home)}><Home aria-hidden="true" />Go home</button>}
        {theirs.map((item) => <button key={item.id} type="button" className="button" onClick={() => go(item.home!)}><Home aria-hidden="true" />Go to {item.home!.name}</button>)}
      </div>}
      <label>City
        <select value={scene.city.id} onChange={(event) => void onMove({ city_id: event.target.value })}>
          <CityOptions cities={cities.data ?? [scene.city]} />
        </select>
      </label>
      <PlacePicker scene={scene} place={place} onPick={setPlace} />
      <button type="button" className="button primary" onClick={() => go({ city_id: scene.city.id, place_id: place })}>Go</button>
      <button type="button" className="text-button" onClick={onDone}>Stay here</button>
    </div>
  )
}

/** Every place in the city, with who is there now (companion/story_around.py): nobody has to go everywhere to find
 * someone. */
function PlacePicker({ scene, place, onPick }: { scene: StoryScene; place: string; onPick: (place: string) => void }) {
  const around = useStoryAround().data?.places
  const here = homeChoice(scene)
  return (
    <label>Place
      <select value={place} onChange={(event) => onPick(event.target.value)}>
        {here && <option value={here.id}>{here.name}</option>}
        {!!scene.homes?.length && <optgroup label="Homes">
          {scene.homes.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.neighborhood})</option>)}
        </optgroup>}
        {placeGroups(scene.places).map(([hood, places]) => (
          <optgroup key={hood} label={hood}>
            {places.map((item) => <option key={item.id} value={item.id}>{placeChoice(item, around?.[item.id])}</option>)}
          </optgroup>))}
      </select>
    </label>
  )
}
