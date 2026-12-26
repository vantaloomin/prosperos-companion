import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { MapPin } from 'lucide-react'
import { api } from '../../api'
import type { View } from '../../companion'
import type { PersonalitySliders, PersonalityView, PetView, Townsperson, TownspersonNow } from '../../types'
import { Loading, Notice } from '../../components/Feedback'
import { ErrorNotice } from '../../components/ErrorNotice'
import { StartTalking } from '../character/StartTalking'
import { useSwitchBack } from '../character/useSwitchBack'
import { firstName } from '../character/panelText'
import { stageText } from '../memories/pairText'
import { adultSideText, townFirstLook, townLeft, townMet, townNow, townRole } from './townText'
import { BecomeThem } from './BecomeThem'
import { PetLines } from '../pets/PetLines'
import { PersonalitySliderList, PersonalitySummary } from '../character/PersonalityFields'

/** Background people the companion keeps running into around town. Hidden until there is someone. */
export function Townsfolk({ name, go }: { name: string; go: (view: View) => void }) {
  const known = useQuery({ queryKey: ['townsfolk'], queryFn: () => api<Townsperson[]>('/life/townsfolk') })
  if (!known.data || known.data.length === 0) return null
  return (
    <section className="today-section" aria-labelledby="townsfolk-heading">
      <h2 id="townsfolk-heading">Around town</h2>
      <p className="subtle">People {firstName(name)} keeps running into. They learn a little more each time.</p>
      <ul className="network-list">
        {known.data.map((person) => <TownItem key={person.key} person={person} go={go} />)}
      </ul>
    </section>
  )
}

function TownItem({ person, go }: { person: Townsperson; go: (view: View) => void }) {
  const [open, setOpen] = useState(false)
  return (
    <li>
      <strong>{person.full}</strong> <span className="subtle">{townRole(person)}. {townMet(person)}{person.stage ? ` ${stageText(person.stage, person.name)}.` : ''}{person.left ? ` ${townLeft(person.left)}` : ''}</span>
      <button type="button" className="text-button" aria-expanded={open} onClick={() => setOpen((value) => !value)}><MapPin aria-hidden="true" />{open ? 'Less' : 'More'}</button>
      {open && <TownDetail person={person} go={go} />}
    </li>
  )
}

function TownDetail({ person, go }: { person: Townsperson; go: (view: View) => void }) {
  const now = useQuery({ queryKey: ['townsfolk', person.key], queryFn: () => api<{ now: TownspersonNow | null; pets?: PetView[] }>(`/life/townsfolk/person?key=${encodeURIComponent(person.key)}`) })
  return (
    <div className="town-detail">
      <p>{townFirstLook(person)}</p>
      <TownLove love={person.love} />
      <ComesAcross person={person} />
      <TownPersonality person={person} go={go} />
      <LifeDetails person={person} />
      {person.goal && <p>Trying to {person.goal}.{person.lately ? ` Last heard: ${person.lately}.` : ''}</p>}
      {person.reached.length > 0 && <p className="subtle">Already managed to {person.reached.join('; ')}.</p>}
      {person.routine && <p className="subtle">Usually {person.routine}.</p>}
      <Heart person={person} />
      <AdultSide person={person} />
      {!person.goal && !person.companion_id && <p className="subtle">Cross paths again to learn more.</p>}
      {now.isPending ? <Loading label="Finding them" /> : now.isError ? <ErrorNotice error={now.error} /> : <>
        <PetLines pets={now.data.pets} />
        {now.data.now && <p className="subtle">{townNow(now.data.now)}</p>}
      </>}
      <TownSwitch person={person} go={go} />
    </div>
  )
}

/** Their flaw, once the companion knows them well, and what they seem to want where the town says it. */
function Heart({ person }: { person: Townsperson }) {
  if (!person.flaw) return null
  return <p>{person.flaw.charAt(0).toUpperCase()}{person.flaw.slice(1)}{person.desire ? `; seems to want ${person.desire}` : ''}.</p>
}

/** How they come across, and from the third meeting how they once described themselves. */
function ComesAcross({ person }: { person: Townsperson }) {
  if (!person.comes_across) return null
  return <p>{person.comes_across}{person.says_they_are ? ` Once said they're ${person.says_they_are}.` : ''}</p>
}

/** With Settings > Realism > Adult side of life on, the list says on its own only what the companion has learned: who
 * they're drawn to, once the companion knows them well. All of it (Settings > Hidden values) stays folded behind Show
 * for each person, so nobody's is on view just because their row is open. */
function AdultSide({ person }: { person: Townsperson }) {
  const [shown, setShown] = useState(false)
  const all = person.adult_side ?? null
  const text = adultSideText(person, shown)
  if (!text && !all) return null
  return (
    <p className="subtle adult-side-line">
      <span className="adult-side-label">Adult side{text ? ' ·' : ''}</span>{text ? ` ${text}` : ''}
      {all && <button type="button" className="text-button inline" aria-expanded={shown} aria-label={`${shown ? 'Hide' : 'Show'} ${person.name}'s adult side`} onClick={() => setShown((value) => !value)}>{shown ? 'Hide' : 'Show'}</button>}
    </p>
  )
}

/** Their personality in short; Edit opens the same sliders as the character form, saved as they move. A companion's is
 * the one on their Character page, and is changed there. */
function TownPersonality({ person, go }: { person: Townsperson; go: (view: View) => void }) {
  const client = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [error, setError] = useState('')
  const found = person.personality
  if (!found?.traits) return null
  const save = async (sliders: PersonalitySliders) => {
    setError('')
    try {
      const saved = await api<PersonalityView>('/life/townsfolk/personality', { key: person.key, sliders })
      client.setQueryData<Townsperson[]>(['townsfolk'], (people) => people?.map((other) => other.key === person.key ? { ...other, personality: saved } : other))
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'That could not be saved.') }
  }
  return (
    <div className="town-personality">
      <div className="town-personality-row">
        <PersonalitySummary traits={found.traits} sliders={found.sliders} />
        {person.companion_id ? <CharacterPageLink companionId={person.companion_id} go={go} /> : !editing && <button type="button" className="text-button" aria-expanded={false} onClick={() => setEditing(true)}>Edit</button>}
      </div>
      {editing && <>
        <PersonalitySliderList traits={found.traits} sliders={found.sliders} onChange={(sliders) => void save(sliders)} />
        <div><button type="button" className="button town-personality-done" onClick={() => setEditing(false)}>Done</button></div>
      </>}
      {error && <p className="field-help-error" role="alert">{error}</p>}
    </div>
  )
}

/** Opens a companion's own Character page, where their personality changes. */
function CharacterPageLink({ companionId, go }: { companionId: string; go: (view: View) => void }) {
  const { switchTo, busy, error } = useSwitchBack(go)
  return (<>
    <button type="button" className="text-button" disabled={busy !== null} onClick={() => void switchTo(companionId, 'character')}>{busy ? 'Opening…' : 'Change on their Character page'}</button>
    {error && <Notice tone="error">{error}</Notice>}
  </>)
}

/** What they have told about their life, and the stories they have shared. */
function LifeDetails({ person }: { person: Townsperson }) {
  const facts = person.facts ?? []
  const stories = person.stories ?? []
  if (facts.length === 0 && stories.length === 0) return null
  return (<>
    {facts.length > 0 && <p>{facts.map((fact) => fact.charAt(0).toUpperCase() + fact.slice(1)).join('. ')}.</p>}
    {stories.length > 0 && <p className="subtle">Told the story of the time they {stories.join('; and the time they ')}.</p>}
  </>)
}

/** Another companion's chat opens; anyone else becomes a companion from the town's profile of
 * them, which can be read and changed first. */
function TownSwitch({ person, go }: { person: Townsperson; go: (view: View) => void }) {
  const { switchTo, busy, error } = useSwitchBack(go)
  const companionId = person.companion_id
  if (person.left) return null  // Nobody can start talking to someone who has left town (companion/cast.py still_here).
  if (!companionId) {
    return (<>
      <div className="form-actions wrap">
        <StartTalking townKey={person.key} name={person.name} go={go} sameAs={person.same_as} quiet />
      </div>
      <BecomeThem person={person} />
    </>)
  }
  return (<>
    <p><button type="button" className="text-button" disabled={busy !== null} onClick={() => void switchTo(companionId)}>{busy ? 'Opening…' : `Open chat with ${person.name}`}</button></p>
    {error && <Notice tone="error">{error}</Notice>}
  </>)
}

/** Where their love life stands, once the companion knows them well enough (companion/world/couples.py). */
function TownLove({ love }: { love?: string | null }) {
  return love ? <p>{love.charAt(0).toUpperCase()}{love.slice(1)}.</p> : null
}
