import { useEffect, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Download, Heart, UserPlus } from 'lucide-react'
import { api } from '../../api'
import type { Dating, DatingGender, DatingProfile, DatingWords } from '../../types'
import { Notice } from '../../components/Feedback'
import { AIMS, aboutMatches, agesAround, finished, fromPersona, GENDERS, knowsYou, showFirst, type Draft } from './datingText'

const INSTALL_MS = 1600
interface SetupProps { words: DatingWords; surface: string; city: string; persona?: Dating['persona']; onSave: (profile: DatingProfile) => Promise<void> }

/** Getting the app: its store page, a short install, then who the user is (skipped when You here says it) and who they
 * are looking for. The app finds out who is around meanwhile, so the deck is ready sooner. */
export function Setup({ words, surface, city, persona, onSave }: SetupProps) {
  const [stage, setStage] = useState<'store' | 'installing' | 'you' | 'them'>('store')
  const [draft, setDraft] = useState<Draft>(() => fromPersona(persona))
  const [busy, setBusy] = useState(false)
  const first = knowsYou(draft) ? 'them' : 'you'
  useQuery({ queryKey: ['dating-around'], queryFn: () => api('/dating/around'), staleTime: Infinity, retry: false })
  useEffect(() => {
    if (stage !== 'installing') return
    const timer = window.setTimeout(() => setStage(first), INSTALL_MS)
    return () => window.clearTimeout(timer)
  }, [stage, first])
  if (stage === 'store' || stage === 'installing') return <Store words={words} surface={surface} installing={stage === 'installing'} onGet={() => setStage('installing')} />
  const set = (change: Partial<Draft>) => setDraft((old) => ({ ...old, ...change }))
  // Who and which ages to show follow who the user says they are, until they pick on the next page.
  const setYou = (change: Partial<Draft>) => set({ ...change, ...('gender' in change ? { interested_in: showFirst(change.gender ?? '') } : {}), ...('age' in change ? agesAround(change.age ?? 0) : {}) })
  const profile = finished(draft)
  const submit = () => {
    if (stage === 'you') { setStage('them'); return }
    if (!profile) return
    setBusy(true)
    void onSave(profile).finally(() => setBusy(false))
  }
  if (busy) return <div className="dating-store dating-searching"><div className="dating-logo" aria-hidden="true"><Heart /></div>
    <div className="dating-progress searching" aria-hidden="true"><span /></div><p role="status">Looking around {city}…</p></div>
  return (
    <form className="form-stack dating-setup" onSubmit={(event) => { event.preventDefault(); submit() }}>
      <h2>{stage === 'you' ? 'About you' : "Who you're looking for"}</h2>
      {stage === 'you' ? <><AboutYou draft={draft} set={setYou} /><Bio draft={draft} set={set} /></>
        : <><p className="subtle">{youLine(draft)} <button type="button" className="text-button inline" onClick={() => setStage('you')}>Change</button></p><LookingFor draft={draft} set={set} /></>}
      <div className="form-actions">
        <button type="submit" className="button primary" disabled={stage === 'you' ? draft.age < 18 || !draft.gender : !profile}>{stage === 'you' ? 'Next' : 'Start looking'}</button>
      </div>
    </form>
  )
}

/** "You: Sam, 31, a man." */
function youLine(draft: Draft): string {
  const who = GENDERS.find(([value]) => value === draft.gender)?.[1].toLowerCase()
  return `You: ${[draft.name.trim(), draft.age, who].filter(Boolean).join(', ')}.`
}

function Store({ words, surface, installing, onGet }: { words: DatingWords; surface: string; installing: boolean; onGet: () => void }) {
  return (
    <div className={`dating-store dating-${surface}`}>
      <div className="dating-logo" aria-hidden="true"><Heart /></div>
      <h2>{words.title}</h2>
      <p className="subtle">{words.tagline} {aboutMatches(words)}</p>
      {installing
        ? <><div className="dating-progress" role="progressbar" aria-label={words.getting}><span /></div><p className="subtle">{words.getting}</p></>
        : <button type="button" className="button primary" onClick={onGet}>{words.app ? <Download aria-hidden="true" /> : <UserPlus aria-hidden="true" />}{words.get}</button>}
      <p className="subtle small">Free. For adults only. Everyone here is someone who lives in town.</p>
    </div>
  )
}

interface StepProps { draft: Draft; set: (change: Partial<Draft>) => void }

export function AboutYou({ draft, set }: StepProps) {
  return <>
    <label>First name <input autoComplete="off" value={draft.name} maxLength={80} onChange={(event) => set({ name: event.target.value })} /></label>
    <label>Age <input type="number" min={18} max={120} required value={draft.age || ''} onChange={(event) => set({ age: Number(event.target.value) })} /></label>
    {draft.age > 0 && draft.age < 18 && <Notice tone="error">You must be 18 or older.</Notice>}
    <label>You are
      <select required value={draft.gender} onChange={(event) => set({ gender: event.target.value as DatingGender })}>
        {!draft.gender && <option value="" disabled>Choose</option>}
        {GENDERS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    </label>
  </>
}

export function Bio({ draft, set }: StepProps) {
  return <label>About you (optional)
    <textarea rows={3} maxLength={1000} value={draft.bio} placeholder="Coffee snob, terrible at karaoke, great at parallel parking." onChange={(event) => set({ bio: event.target.value })} />
  </label>
}

export function LookingFor({ draft, set }: StepProps) {
  const toggle = (gender: DatingGender) => set({ interested_in: draft.interested_in.includes(gender) ? draft.interested_in.filter((item) => item !== gender) : [...draft.interested_in, gender] })
  return <>
    <fieldset><legend>Show me</legend>
      {GENDERS.map(([value, , plural]) => <label key={value} className="checkbox"><input type="checkbox" checked={draft.interested_in.includes(value)} onChange={() => toggle(value)} /> {plural}</label>)}
    </fieldset>
    <fieldset><legend>Looking for</legend>
      {AIMS.map(([value, label]) => <label key={value} className="checkbox"><input type="radio" name="aim" checked={draft.looking_for === value} onChange={() => set({ looking_for: value })} /> {label}</label>)}
    </fieldset>
    <AgeRange draft={draft} set={set} />
  </>
}

/** Two picks from 18 up; "to" never goes below "from". An older most, saved before, stays on the list. */
function AgeRange({ draft, set }: StepProps): ReactNode {
  const most = Math.max(99, draft.age_max)
  return (
    <fieldset className="dating-ages"><legend>Ages</legend>
      <AgePick label="From" from={18} to={most} value={draft.age_min} onChange={(age_min) => set({ age_min, age_max: Math.max(age_min, draft.age_max) })} />
      <span aria-hidden="true">to</span>
      <AgePick label="To" from={draft.age_min} to={most} value={draft.age_max} onChange={(age_max) => set({ age_max })} />
    </fieldset>
  )
}

function AgePick({ label, from, to, value, onChange }: { label: string; from: number; to: number; value: number; onChange: (age: number) => void }) {
  return (
    <select aria-label={label} value={value} onChange={(event) => onChange(Number(event.target.value))}>
      {Array.from({ length: to - from + 1 }, (_, n) => from + n).map((age) => <option key={age} value={age}>{age}</option>)}
    </select>
  )
}
