import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { queueWriteUp, useReady } from '../ready/useReady'
import { api, ApiError } from '../../api'
import { COMPANION_KEY, useWorkspaceSettings, type View } from '../../companion'
import type { CharacterDefinition, CharacterVersion, Companion, Connection, ImageBackend, Relationship } from '../../types'
import { Notice } from '../../components/Feedback'
import { RowGroup } from '../../components/Rows'
import { Field, TextArea, TextInput, Toggle } from '../../components/Fields'
import { RELATIONSHIPS, cleanDefinition, completeDefinition, emptyDefinition, guessTimezone, listTexts, stageNames, timezones } from './definition'
import { PRONOUNS, fieldValue, withField, type DraftField, type FormState } from './drafting'
import { FieldHelp } from './FieldHelp'
import { DetailsToggle } from './CharacterDetails'
import { useCharacterDetails } from './useCharacterDetails'
import { splitReply, splitStart } from './helper'
import { useFormBridge } from '../sidecar/useFormBridge'
import { sidecar } from '../sidecar/store'
import { isActive } from '../ready/readyText'
import { TextingFields } from './TextingFields'
import { Home } from './Home'
import { Pets } from './Pets'
import { Traditions } from './Traditions'
import { Wardrobe } from './Wardrobe'
import { LooksLately } from './LooksLately'
import { Kitchen } from './Kitchen'
import { Media } from './Media'
import { Hobbies } from './Hobbies'
import { LifeAdmin } from './LifeAdmin'
import { WorkLife } from './WorkLife'
import { TraitEditor } from './TraitEditor'
import { LifeFields } from './LifeFields'
import { PerceptionFields } from './PerceptionFields'
import { PersonalityChips, PersonalityFields } from './PersonalityFields'
import { sameLevels } from './personalityText'
import { AdultSideFields } from './AdultSideFields'
import { LooksFields } from './LooksFields'
import { InPhotosField } from './InPhotosField'
import { QuickStart } from './QuickStart'
import { forgetDraft, useKept } from './keptDraft'
import { scheduleProblems } from './schedule'
import { ImportCharacter } from './ImportCharacter'
import { SelfFacts } from './SelfFacts'
import { TakeAlong } from './TakeAlong'
import { BackWhen } from './BackWhen'
import { MainRow } from './MainCompanion'
import { StartOver } from './StartOver'
import { WhoTheyKnow } from './WhoTheyKnow'
import { BringChat } from './BringChat'
import { Lore } from './Lore'
import { Library } from './Library'
import { Voice } from './Voice'
import { Steps } from './Steps'
import { WorkingToward } from './WorkingToward'
import { Family } from './Family'
import { LifeLately } from './LifeLately'
import { TheirLook } from './TheirLook'
import { TheirHoursField } from './TheirHours'

export interface Start { definition: CharacterDefinition; drafted: boolean; attempt: number
  /** Made up by the app's own rules instead of a text model. */
  dealt?: boolean
  /** The user's own form: what they leave empty is dealt when it is saved (companion/dealt.py `rest`). */
  byHand?: boolean
  split?: { filledIn: DraftField[]; homeCity: string } }

export function Character({ companion, go }: { companion: Companion | null; go: (view: View) => void }) {
  const [saved, setSaved] = useState<number | null>(null)
  // A new companion starts with the quick start; the form then reviews the draft or starts empty.
  // Kept with the form while they step away and come back (keptDraft.ts), until the companion exists.
  const [start, setStart] = useKept('start', () => null, !companion)
  useEffect(() => { if (companion) forgetDraft() }, [companion])
  const begin = (definition: CharacterDefinition, how: Omit<Start, 'definition' | 'attempt'>) => {
    forgetDraft('form')
    setStart((current) => ({ definition, ...how, attempt: (current?.attempt ?? 0) + 1 }))
  }
  if (!companion && !start) {
    return (
      <section className="page create-page">
        <CharacterHeading companion={null} go={go} />
        <QuickStart onDraft={(definition, dealt) => begin(definition, { drafted: true, dealt })} onManual={(definition) => begin(definition, { drafted: false, byHand: true })} go={go} />
        <ImportCharacter first onSplit={(result) => begin(result.definition, splitStart(result))} />
      </section>
    )
  }
  // Remount the form on a new version or a new draft so it never edits a stale definition.
  return <CharacterForm key={companion?.active_version_id ?? `new-${start?.attempt}`} companion={companion} start={start} onRestart={() => { forgetDraft('form'); setStart(null) }} go={go} saved={saved} onSaved={setSaved} />
}

interface FormProps {
  companion: Companion | null; start: Start | null; onRestart: () => void; go: (view: View) => void; saved: number | null; onSaved: (version: number) => void
  /** Saving a new character some other way than creating the first companion (a townsperson taking over). */
  create?: { save: (definition: CharacterDefinition) => Promise<Companion>; label: string; /** A quiet line under the button. */ under?: string; heading: ReactNode; notice: ReactNode }
}

export function CharacterForm({ companion, start, onRestart, go, saved, onSaved, create }: FormProps) {
  const client = useQueryClient()
  const connection = useQuery({ queryKey: ['connection'], queryFn: () => api<{ connection: Connection | null }>('/connection').then((data) => data.connection) })
  const [form, setForm] = useKept('form', () => initialForm(companion, start), isNew(companion, create))
  const { definition, texts } = form
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [details, setDetails] = useCharacterDetails()
  // A new character rolls its personality from its own seed; a saved one from its id (companion/world/personality.py).
  const [seed] = useState(() => Math.random().toString(36).slice(2, 12))
  // The drafted "How others see them" lines, which the app picked to suit the drafted personality.
  const [draftedLines] = useState(() => draftedLinesOf(companion, start))
  const setPersonality = (change: Partial<CharacterDefinition>) => setForm((current) => ({ ...current, definition: withPersonality(current.definition, change, draftedLines) }))
  const [result, setResult] = useState<{ tone: 'info' | 'error'; text: string; conflict?: boolean } | null>(null)
  const set = (change: Partial<CharacterDefinition>) => setForm((current) => ({ ...current, definition: { ...current.definition, ...change } }))
  const setText = (key: keyof FormState['texts']) => (value: string) => setForm((current) => ({ ...current, texts: { ...current.texts, [key]: value } }))
  // While "Set it up for me" downloads, the model writes what a new form leaves empty, not the app's lists.
  const downloading = isActive(useReady(!companion).data)
  const problems = scheduleProblems(definition.schedule)
  const chrome = formChrome(companion, start, create, go, onRestart)
  const cleaned = () => cleanDefinition(definition, texts.interests, texts.themes, texts)
  // Rewriting one field with the text model, when one is connected.
  useFormBridge(form, setForm, cleaned)
  const help = (field: DraftField, label: string): ReactNode => connection.data
    ? <FieldHelp field={field} label={label} definition={cleaned} current={fieldValue(form, field)} apply={(value) => setForm((current) => withField(current, field, value))} />
    : null

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setSaving(true)
    setResult(null)
    try {
      if (companion) {
        const saved = await api<Companion>('/companion/versions', { definition: cleaned(), note, expected_version_id: companion.active_version_id })
        client.setQueryData(COMPANION_KEY, saved)
        onSaved(saved.version.number)
        void client.invalidateQueries({ queryKey: ['versions'] })
      } else {
        // Someone filled in by hand gets the rest dealt, unless a model on its way will write it.
        await createCompanion(client, cleaned(), !!start?.byHand && !downloading, create)
        go(await afterCreating())
      }
    } catch (error) {
      setResult({ tone: 'error', text: error instanceof Error ? error.message : 'The character could not be saved.', conflict: error instanceof ApiError && error.status === 409 })
    } finally { setSaving(false) }
  }

  return (
    <section className={companion ? 'page' : 'page create-page'}>
      {chrome.heading}
      {chrome.notice && <div className="start-notice">{chrome.notice}</div>}
      <form className="form-stack" onSubmit={submit}>
        <div className="form-grid character-basics">
          <NameField name={definition.name} creating={!companion} onChange={(name) => set({ name })} />
          <PronounsField value={definition.pronouns} onChange={(pronouns) => set({ pronouns })} />
          <Field label="Relationship" tip="Sets how they think of you and what they are comfortable with. Someone you haven't met yet starts as a Friendship at Just met; Romance starts only with your yes. You can change it later and their memories stay.">
            {(id, hint) => (
              <select id={id} aria-describedby={hint} value={definition.relationship} onChange={(event) => set({ relationship: event.target.value as Relationship })}>
                {RELATIONSHIPS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
              </select>
            )}
          </Field>
          <TextInput label="Where they live" value={definition.location} onChange={(location) => set({ location })} maxLength={200} placeholder="A fictional or real city" tip="This is how they describe where they live. Home city, further down, is what builds their actual days." />
        </div>
        <KnowEachOther definition={definition} creating={!companion} set={set} />
        <TextArea fits label="Who they are" value={definition.identity} onChange={(identity) => set({ identity })} maxLength={4000} placeholder="Age, work, what matters to them" action={help('identity', 'who they are')} />
        <TextArea fits label="Personality" value={definition.personality} onChange={(personality) => set({ personality })} rows={4} maxLength={8000} placeholder="Temperament, habits, what makes them laugh or snap" tip="Specific beats general." action={help('personality', 'their personality')} />
        <PersonalityChips shown={!details} onOpen={() => openPersonality(setDetails)} definition={cleaned} value={definition.personality_sliders} set={setPersonality} seed={seed} />
        <TextArea fits label="Voice" value={definition.voice} onChange={(voice) => set({ voice })} maxLength={4000} placeholder="How they talk: rhythm, humour, words they like" action={help('voice', 'their voice')} />
        <TextArea fits label="Skills" value={texts.skills} onChange={setText('skills')} rows={4} placeholder="One per line: what they are good at, and a few they are only middling at" action={help('skills', 'their skills')} />
        <TextArea fits label="Flaws" value={texts.flaws} onChange={setText('flaws')} rows={4} placeholder="One per line" tip="Real flaws that show up in conversation make them feel like a person." action={help('flaws', 'their flaws')} />
        <TextArea fits rows={2} label="Interests" value={texts.interests} onChange={setText('interests')} placeholder="Separate with commas" action={help('interests', 'their interests')} />
        <TextArea fits label="Background" value={definition.background} onChange={(background) => set({ background })} rows={4} maxLength={12000} placeholder="Where they grew up, family, past jobs and relationships, what shaped them" action={help('background', 'their background')} />
        <TextArea fits label="Appearance" value={definition.appearance} onChange={(appearance) => set({ appearance })} maxLength={4000} placeholder="Build, hair, face, usual style" tip="Pictures of them start from this description, so describe what a camera would see." action={help('appearance', 'their appearance')} />
        <InPhotosField definition={cleaned} value={definition.in_photos} set={set} />
        <Toggle label="Use their name in pictures" checked={Boolean(definition.name_in_pictures)} onChange={(on) => set({ name_in_pictures: on })}
          tip="Helps when image models already know them, like a character from a game or show; anime models always get the name as a tag. For an original character, the name gives the model nothing to draw, and it can show up as lettering in the picture." />
        <TheirHoursField definition={definition} companion={companion} set={set} />
        <DetailsToggle shown={details} onChange={setDetails} />
        {details && <>
          <LooksFields definition={cleaned} looks={definition.looks} set={set} />
          <TextInput label="Their time zone" value={definition.timezone} onChange={(timezone) => set({ timezone })} suggestions={timezones()} maxLength={64} placeholder="America/New_York" tip="Sets their day: when they wake, work and sleep. Start typing to pick from the list. It can differ from yours." />
          <TextingFields value={definition.texting} onChange={(texting) => set({ texting })} />
          <TextArea fits label="Routine in their words" value={definition.routine} onChange={(routine) => set({ routine })} maxLength={8000} placeholder="How they describe a typical day" tip="The weekly routine below is what their life actually follows." action={help('routine', 'their routine')} />
          <LifeFields definition={definition} set={set} themes={texts.themes} setThemes={setText('themes')} help={help} />
          <PersonalityFields definition={cleaned} value={definition.personality_sliders} set={setPersonality} seed={seed} />
          <PerceptionFields definition={cleaned} seenAs={definition.seen_as ?? ''} seesSelf={definition.sees_self ?? ''} set={set} />
          <AdultSideFields definition={cleaned} value={definition.intimacy} set={set} />
          <TraitEditor traits={definition.emotional_traits} onChange={(emotional_traits) => set({ emotional_traits })} />
          <TextArea fits label="How they react to time apart" value={definition.absence_reaction} onChange={(absence_reaction) => set({ absence_reaction })} maxLength={2000}
            placeholder="Left empty, they are relaxed about time apart" tip="Left empty, they never make you feel guilty for time apart." />
        </>}
        {companion && <TextInput label="What changed" value={note} onChange={setNote} maxLength={500} placeholder="A note for the version history" />}
        <SaveBar creating={!companion} started={begun(definition)} saving={saving} label={chrome.label} under={create?.under} problems={problems} ready={nameReady(definition.name, !companion)}>
          <SaveFeedback result={result} saved={savedNow(saved, companion)} onReload={() => void client.invalidateQueries({ queryKey: COMPANION_KEY })} />
        </SaveBar>
        <VersionLine companion={companion} />
      </form>
      {companion && <SavedSections companion={companion} details={details} go={go} />}
    </section>
  )
}

/** What a saved companion has beyond the form; their home, wardrobe and own facts are life details too. */
function SavedSections({ companion, details, go }: { companion: Companion; details: boolean; go: (view: View) => void }) {
  const name = companion.version.name
  return (<>
    {/* Fold rows in five groups (Iris, 4c): each opens to its detail. What belongs to the whole world is in Worlds. */}
    <RowGroup className="character-folds" label="Their life">
      <MainRow id={companion.id} />
      <Steps name={name} />
      <Family name={name} />
      <WorkingToward name={name} />
      {details && <>
        <LifeLately />
        <WorkLife />
        <Home name={name} />
        <Kitchen />
        <Pets name={name} />
        <Hobbies name={name} />
        <Media />
        <Traditions />
        <LifeAdmin />
      </>}
    </RowGroup>
    <RowGroup className="character-folds" label="Look and voice">
      <TheirLook name={name} />
      <Voice name={name} />
      {details && <>
        <Wardrobe />
        <LooksLately name={name} />
      </>}
    </RowGroup>
    <RowGroup className="character-folds" label="What they know">
      {details && <SelfFacts name={name} />}
      <WhoTheyKnow name={name} />
      <Lore />
      <Library name={name} />
    </RowGroup>
    <RowGroup className="character-folds" label="Your history">
      <BringChat companion={companion} />
      <BackWhen id={companion.id} name={name} />
    </RowGroup>
    <RowGroup className="character-folds" label="Move or start over">
      <TakeAlong id={companion.id} name={name} />
      <StartOver name={name} go={go} />
    </RowGroup>
  </>)
}

/** The heading, the notice above a new character and the save button's words. */
function formChrome(companion: Companion | null, start: Start | null, create: FormProps['create'], go: (view: View) => void, onRestart: () => void) {
  if (create) return { heading: create.heading, notice: create.notice, label: create.label }
  return {
    heading: <CharacterHeading companion={companion} go={go} />,
    notice: companion ? null : <StartNotice start={start} onRestart={onRestart} />,
    label: companion ? 'Save new version' : 'Create companion',
  }
}

/** Saves a new character; `deal` fills in what a form filled in by hand left empty first (companion/dealt.py `rest`). */
async function createCompanion(client: QueryClient, written: CharacterDefinition, deal: boolean, create: FormProps['create']) {
  const body = deal ? (await api<{ definition: CharacterDefinition }>('/companion/draft/rest', written)).definition : written
  const saved = create ? await create.save(body) : await api<Companion>('/companion', body)
  client.setQueryData(COMPANION_KEY, saved)
  void client.invalidateQueries({ queryKey: ['versions'] })
  if (!create) await queueWriteUp(client, { name: saved.version.name, relationship: body.relationship, home_city: body.home_city, timezone: body.timezone })
}

/** A new companion gets the profile pictures step when an image backend is ready; otherwise the chat. */
async function afterCreating(): Promise<View> {
  try {
    const { backends } = await api<{ backends: ImageBackend[] }>('/images/backends')
    return backends.some((backend) => backend.in_world && !backend.blocked_reason) ? 'portraits' : 'conversation'
  } catch { return 'conversation' }
}

/** New personality sliders; when they change what a drafted character is like and the user left the drafted "How
 * others see them" lines alone, those lines are cleared so the app picks new ones that suit (perception.py). */
function withPersonality(definition: CharacterDefinition, change: Partial<CharacterDefinition>, drafted: { seen_as: string; sees_self: string } | null): CharacterDefinition {
  const next = { ...definition, ...change }
  const untouched = drafted && (definition.seen_as ?? '') === drafted.seen_as && (definition.sees_self ?? '') === drafted.sees_self && (drafted.seen_as || drafted.sees_self)
  return untouched && !sameLevels(definition.personality_sliders, next.personality_sliders) ? { ...next, seen_as: '', sees_self: '' } : next
}

/** Show details, then bring the Personality panel into view once it is there. */
function openPersonality(setDetails: (shown: boolean) => void) {
  setDetails(true)
  window.requestAnimationFrame(() => document.getElementById('personality-title')?.scrollIntoView({ block: 'start' }))
}

function draftedLinesOf(companion: Companion | null, start: Start | null) {
  return start?.drafted && !companion ? { seen_as: start.definition.seen_as ?? '', sees_self: start.definition.sees_self ?? '' } : null
}

/** Only a first companion's form is kept while the user steps away; a saved one reopens from its version. */
function isNew(companion: Companion | null, create: FormProps['create']): boolean {
  return !companion && !create
}

function initialForm(companion: Companion | null, start: Start | null): FormState {
  const definition = companion ? completeDefinition(companion.version.definition) : start?.definition ?? emptyDefinition(guessTimezone())
  return { definition, texts: listTexts(definition) }
}

/** A new companion left without a name gets one that fits (companion/characters.py); an existing one keeps one. */
function NameField({ name, creating, onChange }: { name: string; creating: boolean; onChange: (name: string) => void }) {
  return <TextInput label="Name" value={name} onChange={onChange} required={!creating} maxLength={120}
    placeholder={creating ? 'Left empty, they get one that fits' : undefined} tip="What they go by. Their family shares the last name." />
}

function PronounsField({ value, onChange }: { value: CharacterDefinition['pronouns']; onChange: (value: CharacterDefinition['pronouns']) => void }) {
  return (
    <Field label="Pronouns" tip="Left alone, they are read from the description below.">
      {(id, hint) => (
        <select id={id} aria-describedby={hint} value={value ?? ''} onChange={(event) => onChange(event.target.value as CharacterDefinition['pronouns'])}>
          <option value="">From their description</option>
          {PRONOUNS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select>
      )}
    </Field>
  )
}

/** The save button with whatever stands in its way. Once there is something of a new person it stays at the bottom of the
 * screen, so a long draft never hides it. */
function SaveBar({ creating, started, saving, label, under, problems, ready, children }: { creating: boolean; started: boolean; saving: boolean; label: string; under?: string; problems: string[]; ready: boolean; children: ReactNode }) {
  return (
    <div className={creating ? `save-bar create-bar${started ? ' started' : ''}` : 'save-bar'}>
      {children}
      {problems.length > 0 && <Notice tone="error">{problems.join(' ')}</Notice>}
      <div className="form-actions">
        <button type="submit" className="button primary" disabled={saving || !ready || problems.length > 0}>{saving && creating ? 'Creating…' : label}</button>
      </div>
      {under && <p className="subtle save-under">{under}</p>}
    </div>
  )
}

function begun({ name, identity, personality, voice, background, appearance }: CharacterDefinition): boolean {
  return [name, identity, personality, voice, background, appearance].some((text) => text.trim())
}

function nameReady(name: string, creating: boolean): boolean {
  return creating || name.trim() !== ''
}

/** The version just saved, while the form still shows it. */
function savedNow(saved: number | null, companion: Companion | null): number | null {
  return saved !== null && saved === companion?.version.number ? saved : null
}

export function StartNotice({ start, onRestart }: { start: Start | null; onRestart: () => void }) {
  if (!start?.drafted) {
    return <p className="subtle">{start?.byHand && 'Leave their job or week empty and the app fills it in. Leave it all empty and it makes up the whole person. '}<button type="button" className="text-button inline" onClick={onRestart}>Back to the quick start</button></p>
  }
  return (
    <Notice action={<span className="start-actions">
      {!start.dealt && <button type="button" className="text-button" onClick={() => sidecar.show()}>Ask the Sidecar</button>}
      <button type="button" className="text-button" onClick={onRestart}>Start over</button>
    </span>}>{startText(start)}</Notice>
  )
}

function startText(start: Start): string {
  if (start.split) return `${splitReply({ definition: start.definition, filled_in: start.split.filledIn, home_city: start.split.homeCity })} Change anything you like. Nothing is saved until you create them.`
  return `This is a draft${start.dealt ? ' from the app’s own lists' : ''}. Change anything you like, now or later. Nothing is saved until you create them.`
}

function CharacterHeading({ companion, go }: { companion: Companion | null; go: (view: View) => void }) {
  const loraMaker = useWorkspaceSettings().data?.lora_maker
  return (<>
    <header className="page-header">
      <div>
        {companion ? <h2 className="visually-hidden">Character</h2> : <h1>Create your companion</h1>}
        {!companion && <p className="subtle">Nothing here is required, and you can change everything later.</p>}
      </div>
      {/* Profile pictures open from their picture in the profile header. */}
      {companion && loraMaker && <div className="form-actions">
        <button type="button" className="button" onClick={() => go('appearance')}>Look and LoRA</button>
      </div>}
    </header>
  </>)
}

function SaveFeedback({ result, saved, onReload }: { result: { tone: 'info' | 'error'; text: string; conflict?: boolean } | null; saved: number | null; onReload: () => void }) {
  if (result) return <Notice tone={result.tone} action={result.conflict ? <button type="button" className="text-button" onClick={onReload}>Load the latest version</button> : undefined}>{result.text}</Notice>
  return saved ? <Notice>Saved version {saved}. It applies from the next reply.</Notice> : null
}

/** One quiet line under Save: which version this is and when changes land, with History when there are earlier ones.
 * Saving makes a new version that applies from the next reply; earlier messages keep the version they used. */
function VersionLine({ companion }: { companion: Companion | null }) {
  const versions = useQuery({ queryKey: ['versions'], enabled: !!companion, queryFn: () => api<CharacterVersion[]>('/companion/versions') })
  if (!companion) return null
  const line = `Version ${companion.version.number} · changes apply from the next reply`
  if (!versions.data || versions.data.length < 2) return <p className="version-line">{line}</p>
  const current = companion.active_version_id
  return (
    <details className="version-line">
      <summary><span>{line}</span><span className="version-history">History</span></summary>
      <ol reversed>
        {[...versions.data].reverse().map((version) => (
          <li key={version.id}>
            <span>Version {version.number}{version.id === current ? ' (current)' : ''}</span>
            <small>{new Date(version.effective_at).toLocaleString()}{version.note ? ` · ${version.note}` : ''}</small>
          </li>
        ))}
      </ol>
    </details>
  )
}

/** How close they start (only when making them; afterwards it is changed in Memories) and how you know each other. */
function KnowEachOther({ definition, creating, set }: { definition: CharacterDefinition; creating: boolean; set: (change: Partial<CharacterDefinition>) => void }) {
  return (
    <div className="form-grid">
      {creating && (
        <Field label="How close you start" tip="Just met unless you pick otherwise. It grows from here as you talk, and you can change it any time later in Memories.">
          {(id, hint) => (
            <select id={id} aria-describedby={hint} value={definition.starting_closeness ?? 1} onChange={(event) => set({ starting_closeness: Number(event.target.value) })}>
              {stageNames(definition.relationship).map((stage, index) => <option key={stage} value={index + 1}>{stage}</option>)}
            </select>
          )}
        </Field>
      )}
      <TextArea fits label="How you know each other" value={definition.history_together ?? ''} onChange={(history_together) => set({ history_together })} rows={2} maxLength={2000}
        placeholder="Roommates all through college; we still get breakfast most Sundays." tip="Your history together so far, so a close start has something real behind it." />
    </div>
  )
}
