import { useState, type FormEvent, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { SuggestInput } from '../../components/SuggestInput'
import { api } from '../../api'
import type { CareerSummary, CircleLove, CirclePerson } from '../../types'
import { InfoTip } from '../../components/InfoTip'
import { LOVE_CHOICES, LOVE_TIP, appLove, loveSuggestions, withPartner, type LovePick, type LoveValues } from './loveText'
import { useCircleLove } from './useCircleLove'
import { NOTE_MAX, RELATION_WORDS, appKnowing, knowingChoices, knowingHint, knowingPick, aboutChange, aboutForm, aboutSaved, ageClamp, noteCount, placeWords, type AboutValues } from './circleText'
import { useCircleHome } from './useCircleHome'
import { PAIR_STAGES } from '../memories/pairText'

/** What came of a change; `undo` takes it back, and makes the line a quiet one (Iris). */
export type ActFeedback = { tone: 'info' | 'error'; text: string; undo?: () => Promise<unknown> }
export type Act = (action: () => Promise<unknown>, done: string, local?: (feedback: ActFeedback) => void, undo?: () => Promise<unknown>) => Promise<boolean>

interface Props {
  person?: CirclePerson
  companion: string
  act: Act
  onDone: (saved: boolean) => void
  /** Where the saved notice goes: inside the edited card (Iris R8). */
  local?: (feedback: { tone: 'info' | 'error'; text: string }) => void
}

/** Changing someone in the circle, or adding someone by hand (`person` left out): who they are, where they live,
 * their work and a note the chat reads. The app picks anything left blank when adding; when changing, only what
 * changed is sent. It fills the card it belongs to (Iris R1). */
export function PersonForm({ person, companion, act, onDone, local }: Props) {
  const form = aboutForm(person)
  const [values, setValues] = useState<AboutValues>(form.values)
  const careers = useQuery({ queryKey: ['careers'], queryFn: () => api<CareerSummary[]>('/world/careers'), staleTime: Infinity })
  const jobs = [...new Set((careers.data ?? []).filter((career) => !career.adult).map((career) => career.name))].sort()
  const set = (change: Partial<AboutValues>) => setValues((current) => ({ ...current, ...change }))
  const prefix = `about-${person?.id ?? 'new'}`
  const love = useCircleLove(person)
  const pick = person ? undefined : 'Let the app pick'
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const change = { ...aboutChange(form.values, values, !person), ...love.change() }
    if (person && Object.keys(change).length === 0) { onDone(false); return }
    const path = person ? `/life/circle/${person.id}/about` : '/life/circle/people'
    if (await act(() => api(path, change, person ? 'PUT' : 'POST'), aboutSaved(person, values.name.trim(), companion), local)) onDone(true)
  }
  const count = noteCount(values.note)
  return (
    <form className="circle-form" onSubmit={(event) => void submit(event)} aria-label={form.title(companion)}>
      {!person && <p className="subtle">Someone in {companion}'s life. Anything you leave blank, the app picks.</p>}
      <Text id={`${prefix}-name`} label="Name">
        <input id={`${prefix}-name`} value={values.name} maxLength={60} required autoComplete="off" autoFocus={!person} onChange={(event) => set({ name: event.target.value })} />
      </Text>
      <Text id={`${prefix}-role`} label={`Who they are to ${companion}`}>
        <SuggestInput id={`${prefix}-role`} value={values.role} options={RELATION_WORDS} placeholder={person ? undefined : 'Friend'} required={!!person} maxLength={40} onChange={(role) => set({ role })} />
      </Text>
      <Knowing prefix={prefix} person={person} companion={companion} values={values} set={set} />
      <Start prefix={prefix} person={person} companion={companion} values={values} set={set} />
      {love.info && love.values && <LoveLife prefix={prefix} info={love.info} values={love.values} set={love.set} />}
      <Basics prefix={prefix} values={values} set={set} adding={!person} current={form.values.age} />
      <div className="circle-form-row circle-form-work">
        <Text id={`${prefix}-job`} label="Job" hint="In your words, like Photography student or Retired. Their hours follow the job.">
          <SuggestInput id={`${prefix}-job`} value={values.job} options={jobs} placeholder={pick} maxLength={60} describedBy={`${prefix}-job-hint`} onChange={(job) => set({ job })} />
        </Text>
        <Text id={`${prefix}-employer`} label="Where they work">
          <input id={`${prefix}-employer`} value={values.employer} maxLength={80} autoComplete="off" placeholder={pick} onChange={(event) => set({ employer: event.target.value })} />
        </Text>
      </div>
      <Text id={`${prefix}-note`} label="About them" hint={`${companion} keeps this in mind when they come up in chat.${count ? ` ${count}` : ''}`}>
        <textarea id={`${prefix}-note`} value={values.note} maxLength={NOTE_MAX} rows={3} aria-describedby={`${prefix}-note-hint`}
          onChange={(event) => set({ note: event.target.value })} />
      </Text>
      <div className="rename-row circle-form-actions">
        <button type="submit" className="button primary">{form.submit}</button>
        <button type="button" className="button quiet" onClick={() => onDone(false)}>Cancel</button>
      </div>
    </form>
  )
}

interface KnowingProps { prefix: string; person?: CirclePerson; companion: string; values: AboutValues; set: (change: Partial<AboutValues>) => void }

/** Whether they and the companion know each other, or only one knows of the other (companion/life/circle.py
 * `knowing`): the app picks from who they are and the note ("never met"); someone one-sided has no closeness yet. */
function Knowing({ prefix, person, companion, values, set }: KnowingProps) {
  const name = values.name.trim() || person?.name || ''
  const hint = knowingHint(values.knowing || appKnowing(person) || 'both', name, companion) || undefined
  return (
    <Text id={`${prefix}-knowing`} label={`Do they and ${companion} know each other?`} hint={hint}>
      <select id={`${prefix}-knowing`} value={values.knowing} aria-describedby={hint ? `${prefix}-knowing-hint` : undefined} onChange={(event) => set({ knowing: knowingOf(event.target.value) })}>
        <option value="">{knowingPick(person)}</option>
        {knowingChoices(name, companion).map((choice) => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
      </select>
    </Text>
  )
}

/** How close they are with the companion, where the two of them start; not for someone only one of them knows. */
function Start({ prefix, person, companion, values, set }: KnowingProps) {
  if ((values.knowing || person?.knowing || 'both') !== 'both') return null
  return (
    <Text id={`${prefix}-start`} label={`How close they are with ${companion}`} hint="Where the two of them start. It moves as their days go on.">
      <select id={`${prefix}-start`} value={values.start} aria-describedby={`${prefix}-start-hint`} onChange={(event) => set({ start: event.target.value })}>
        <option value="">{appPick(person)}</option>
        {PAIR_STAGES.map((stage, index) => <option key={stage} value={String(index + 1)}>{stage}</option>)}
      </select>
    </Text>
  )
}

interface LoveProps { prefix: string; info: CircleLove; values: LoveValues; set: (change: Partial<LoveValues>) => void }

/** Their own love life, after closeness: the app's while left to it; "Who with" only for someone with a partner, one
 * row on desktop and stacked on a phone (Iris, relationship control direction). */
function LoveLife({ prefix, info, values, set }: LoveProps) {
  const people = loveSuggestions(info)
  const id = `${prefix}-love`
  return (
    <div className="circle-form-row">
      <div className="circle-field">
        <span className="label-with-tip"><label htmlFor={id}>Their love life</label><InfoTip id={`${id}-tip`} label="Their love life" text={LOVE_TIP} /></span>
        <select id={id} value={values.love} aria-describedby={`${id}-tip`} onChange={(event) => set({ love: loveOf(event.target.value) })}>
          <option value="">{appLove(info)}</option>
          {LOVE_CHOICES.map((choice) => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
        </select>
      </div>
      {withPartner(values.love) && (
        <Text id={`${prefix}-partner`} label="Who with">
          <SuggestInput id={`${prefix}-partner`} value={values.partner} options={people.options} notes={people.notes} placeholder="Let the app pick" maxLength={60} onChange={(partner) => set({ partner })} />
        </Text>
      )}
    </div>
  )
}

const loveOf = (value: string): LovePick => LOVE_CHOICES.some((choice) => choice.value === value) ? value as LovePick : ''

const knowingOf = (value: string): AboutValues['knowing'] => value === 'both' || value === 'they' || value === 'companion' ? value : ''

/** "Let the app pick (Comfortable)": what the app picked, while the card's own stage line is hidden (Iris). */
const appPick = (person?: CirclePerson) => person?.stage && !person.start_stage ? `Let the app pick (${person.stage.name})` : 'Let the app pick'

interface BasicsProps { prefix: string; values: AboutValues; set: (change: Partial<AboutValues>) => void; adding: boolean; current: string }

/** Pronouns and age on one row, then where they live; "Let the app pick" for each when adding (Iris R2, R4, R5). */
function Basics({ prefix, values, set, adding, current }: BasicsProps) {
  const [ageNote, setAgeNote] = useState('')
  const blurAge = () => {
    const clamped = ageClamp(values.age, current)
    setAgeNote(clamped.note)
    if (clamped.value !== values.age) set({ age: clamped.value })
  }
  const pick = adding ? <option value="">Let the app pick</option> : null
  const place = placeWords(useCircleHome())
  return <>
    <div className="circle-form-row">
      <Text id={`${prefix}-pronouns`} label="Pronouns">
        <select id={`${prefix}-pronouns`} value={values.pronouns} onChange={(event) => set({ pronouns: event.target.value })}>
          {pick}
          <option value="she/her">she/her</option>
          <option value="he/him">he/him</option>
          <option value="they/them">they/them</option>
        </select>
      </Text>
      <Text id={`${prefix}-age`} label="Age" hint={ageNote || undefined}>
        <input id={`${prefix}-age`} value={values.age} inputMode="numeric" maxLength={4} autoComplete="off" placeholder={adding ? 'Let the app pick' : undefined}
          aria-describedby={ageNote ? `${prefix}-age-hint` : undefined} onBlur={blurAge}
          onChange={(event) => { setAgeNote(''); set({ age: event.target.value.replace(/\D/g, '') }) }} />
      </Text>
    </div>
    <Text id={`${prefix}-local`} label="Where they live">
      <select id={`${prefix}-local`} value={values.local} onChange={(event) => set({ local: placeOf(event.target.value) })}>
        {pick}
        <option value="here">{place.here}</option>
        <option value="away">{place.away}</option>
      </select>
    </Text>
  </>
}

const placeOf = (value: string): AboutValues['local'] => value === 'here' || value === 'away' ? value : ''

/** A label, the control and an optional hint (`{id}-hint`). */
function Text({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="circle-field">
      <label htmlFor={id}>{label}</label>
      {children}
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  )
}

