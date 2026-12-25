import { useState, type ReactNode } from 'react'
import { api } from '../../api'
import type { KindChoices, Persona, PersonaGender, World, Worlds } from '../../types'
import { Field, TextArea, TextInput } from '../../components/Fields'
import { Notice } from '../../components/Feedback'
import { InfoTip } from '../../components/InfoTip'
import { GENDERS, MONTHS, birthdayOf, birthdayParts, daysIn, fitAge } from './worldsText'
import { KindFields } from '../kinds/KindFields'
import { lifeAge, longLived, pickedLifespan } from '../kinds/kindText'
import { CityPick, SOMEWHERE_NEW } from './CityPick'
import { PersonaFood } from './PersonaFood'
import { PersonaPets } from './PersonaPets'
import { PersonaHome } from './PersonaHome'
import { PersonaPicture } from './PersonaPicture'
import { newDraft, personaBody, readyToMake, type PersonaDraft } from './personaDraft'
import { usePersonaSaving } from './usePersonaSaving'

type Set = (change: Partial<PersonaDraft>) => void
type Keep = (change?: Partial<PersonaDraft>) => void

/** Who the user is, in the world they are in: each change is saved as it is made, like the rest of Settings. Only the
 * user says this; companions know only what is written here, and nothing left blank is made up. */
export function PersonaHere({ persona, world, onSaved }: { persona: Persona; world: World; onSaved: (data: Worlds) => void }) {
  const { draft, saved, error, set, keep } = usePersonaSaving(persona, world, onSaved)
  return (
    <section className="settings-section form-stack persona-form" aria-labelledby="persona-heading">
      <PersonaTitle id="persona-heading" title="You here" tip="Your companions in this persona's worlds know you by this, from the next message. Leave anything blank to keep it to yourself.">
        <span className="subtle persona-saved" role="status">{saved ? 'Saved' : ''}</span>
      </PersonaTitle>
      {error && <Notice tone="error">{error}</Notice>}
      <PersonaFields persona={persona} kinds={persona.kind_shown} draft={draft} set={set} keep={keep}
        picture={<PersonaPicture persona={persona} looks={draft.looks} onChange={onSaved} />} />
      {draft.home && <PersonaHome world={world} draft={draft.home} onChange={(home) => keep({ home })} />}
    </section>
  )
}

/** `cityId` is the city the user is in now, listed in the city picker even before the cities load; `kinds` is what
 * the Kind pickers offer. */
interface NewPersonaFormProps { cityId: string; kinds?: KindChoices; onMade: () => void; onCancel: () => void }

/** A new persona, made with a world of their own in the city picked here; the form closes once they are made. */
export function NewPersonaForm({ cityId, kinds, onMade, onCancel }: NewPersonaFormProps) {
  const [draft, setDraft] = useState(newDraft)
  const [city, setCity] = useState(SOMEWHERE_NEW)
  const [making, setMaking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const set = (change: Partial<PersonaDraft> = {}) => { setDraft((old) => ({ ...old, ...change })); setError(null) }
  const ready = readyToMake(draft)
  const make = async () => {
    setMaking(true)
    try {
      await api('/worlds/personas', { ...personaBody(draft), city_id: city })
      onMade()
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'That was not saved.') } finally { setMaking(false) }
  }
  return (
    <form className="settings-section form-stack persona-form" aria-labelledby="new-persona-heading" onSubmit={(event) => { event.preventDefault(); if (ready) void make() }}>
      <PersonaTitle id="new-persona-heading" title="New persona" tip="Who will you be? They get a world of their own with new people in it, and you make the first companion there. Leave anything but the name blank to keep it to yourself." />
      <PersonaFields kinds={kinds} draft={draft} set={set} keep={set} />
      <CityPick value={city} currentId={cityId} disabled={making} onChange={setCity} />
      <div className="form-actions">
        <button type="submit" className="button primary" disabled={!ready || making}>{making ? 'Making their world…' : 'Make this persona'}</button>
        <button type="button" className="text-button" onClick={onCancel}>Cancel</button>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
    </form>
  )
}

function PersonaTitle({ id, title, tip, children }: { id: string; title: string; tip: string; children?: ReactNode }) {
  return (
    <div className="persona-form-title">
      <h2 id={id} tabIndex={-1}>{title}</h2>
      <InfoTip id={`${id}-about`} label={title} text={tip} />
      {children}
    </div>
  )
}

/** `set` follows the typing; `keep` is a change to hold on to: a pick, or a box the user has left. */
interface PersonaFieldsProps { persona?: Persona; kinds?: KindChoices; draft: PersonaDraft; set: Set; keep: Keep; picture?: ReactNode }

function PersonaFields({ persona, kinds, draft, set, keep, picture }: PersonaFieldsProps) {
  const done = () => keep()
  return <>
    <div className="persona-grid">
      <TextInput label="Name" value={draft.name} maxLength={80} required={!persona} placeholder="Your name" onChange={(name) => set({ name })} onBlur={done} />
      <Field label="Gender">{(id, describedBy) => (
        <select id={id} aria-describedby={describedBy} value={draft.gender} onChange={(event) => keep({ gender: event.target.value as PersonaGender })}>
          {GENDERS.map(([value, label]) => <option key={value || 'none'} value={value}>{label}</option>)}
        </select>
      )}</Field>
      <AgeAndKind persona={persona} kinds={kinds} draft={draft} set={set} keep={keep} />
      <BirthdayField value={draft.birthday} keep={keep} />
    </div>
    <TextArea label="About you" value={draft.about} rows={3} maxLength={2000} onChange={(about) => set({ about })} onBlur={done}
      placeholder="Works nights as a paramedic, loves old films." />
    <PersonaFood persona={persona} diet={draft.diet} avoids={draft.avoids} onChange={keep} />
    <TextArea label="How you look" value={draft.looks} rows={2} maxLength={600} onChange={(looks) => set({ looks })} onBlur={done}
      placeholder="Short dark curls, freckles, round glasses."
      tip="For pictures of you with a companion. A few things a camera can see." />
    {picture}
    <PersonaPets drafts={draft.pets} onChange={(pets) => set({ pets })} onDone={(pets) => keep({ pets })} persona={persona} />
  </>
}

/** The age, typed, with Kind and How long you live, which say how old it may be. An age outside the range moves to the
 * nearest one and a quiet line says so. */
function AgeAndKind({ persona, kinds, draft, set, keep }: Omit<PersonaFieldsProps, 'picture'>) {
  const [note, setNote] = useState('')
  const found = foundKind(persona?.kind_shown)
  const spanOf = (kind: string, lifespan: number | null) => kinds ? pickedLifespan(kinds, kind, lifespan, found.years) : 80
  const span = spanOf(draft.kind, draft.lifespan)
  const fit = (change: { kind: string; lifespan: number | null }) => {
    const fitted = fitAge(draft.age, longLived(spanOf(change.kind, change.lifespan)))
    setNote(fitted.note)
    return { ...change, age: fitted.age }
  }
  const age = draft.age ? Number(draft.age) : null
  const life = age === null || span === 80 ? null : lifeAge(age, span)
  return <>
    <TextInput label="Age" value={draft.age} inputMode="numeric" maxLength={4} placeholder="Not said" hint={note && <span role="status">{note}</span>}
      onChange={(typed) => { setNote(''); set({ age: typed.replace(/\D/g, '') }) }} onBlur={() => keep({ age: fit({ kind: draft.kind, lifespan: draft.lifespan }).age })} />
    {/* Read from About you until the user picks, as on the Character page (companion/world/lifespans.py). */}
    {kinds && <KindFields id="persona" you choices={kinds} age={age}
      shown={{ kind: draft.kind || found.kind, label: '', own: draft.lifespan, years: span, kind_years: span, life_age: life }}
      found={{ kind: found.kind, label: found.label, source: found.kind !== 'human' ? 'words' : 'app' }}
      picked={draft.kind} own={draft.lifespan} onChange={(change) => keep(fit(change))} />}
  </>
}

/** Month and day, picked; there is no birthday until both are. */
function BirthdayField({ value, keep }: { value: string; keep: Keep }) {
  const { month, day } = birthdayParts(value)
  return <Field label="Birthday" tip="Companions remember it and wish you a happy birthday.">{(id, describedBy) => (
    <div className="birthday-picks">
      <select id={id} aria-label="Birthday month" aria-describedby={describedBy} value={month} onChange={(event) => keep({ birthday: birthdayOf(Number(event.target.value), day) })}>
        <option value={0}>Not said</option>
        {MONTHS.map((name, index) => <option key={name} value={index + 1}>{name}</option>)}
      </select>
      <select aria-label="Birthday day" value={day} disabled={!month} onChange={(event) => keep({ birthday: birthdayOf(month, Number(event.target.value)) })}>
        <option value={0}>Day</option>
        {Array.from({ length: daysIn(month) }, (_, index) => <option key={index} value={index + 1}>{index + 1}</option>)}
      </select>
    </div>
  )}</Field>
}

/** The kind the app read from About you (as last saved), human for a new persona. */
function foundKind(shown: Persona['kind_shown']) {
  if (!shown) return { kind: 'human', label: 'Human', years: 80 }
  const listed = shown.kinds.find((item) => item.id === shown.found)
  return { kind: shown.found, label: shown.found_label, years: listed ? listed.lifespan : 80 }
}
