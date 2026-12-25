import { useState, type FormEvent, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { BookOpen, Pencil, UserMinus, UsersRound } from 'lucide-react'
import { api } from '../../api'
import type { CirclePerson, ShareablePerson } from '../../types'
import { Notice } from '../../components/Feedback'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { refocus } from '../character/refocus'
import { SuggestInput } from '../../components/SuggestInput'
import { RELATION_WORDS, personFacts, personWork } from './circleText'
import type { Act } from './PersonForm'

type Feedback = { tone: 'info' | 'error'; text: string }

/** Another companion's name, opening their page: they become the one in focus, and this page shows their life. */
export function CompanionLink({ id, name }: { id: string; name: string }) {
  const client = useQueryClient()
  const open = async () => {
    await api('/companion/cast/focus', { companion_id: id })
    await refocus(client)
  }
  return <button type="button" className="text-button inline" onClick={() => void open()}>{name}</button>
}

/** Someone from another companion's circle, or someone met: the same person, looking like everyone else here (Iris,
 * shared people 2), changed on their own companion's page. Here the user changes only who they are to this companion, or takes them
 * out of this companion's life. */
export function SharedCard({ person, companion, act, diary }: { person: CirclePerson; companion: string; act: Act; diary: () => ReactNode }) {
  const [editing, setEditing] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [showDiary, setShowDiary] = useState(false)
  const [notice, setNotice] = useState<Feedback | null>(null)
  const shared = person.shared
  const owner = shared?.owner ?? ''
  const remove = async () => {
    setRemoving(false)
    await act(() => api(`/life/circle/shared/${person.id}/remove`, {}), `${person.name} is no longer part of ${companion}'s life.${shared ? ` They stay in ${owner}'s.` : ''}`)
  }
  return (
    <div className="person-card">
      <header>
        <p className="subtle">{personFacts(person)}</p>
        <KnownFrom person={person} />
      </header>
      <div aria-live="polite">{notice && <Notice tone={notice.tone}>{notice.text}</Notice>}</div>
      {editing
        ? <RoleForm person={person} companion={companion} act={act} local={setNotice} onDone={() => setEditing(false)} />
        : <SharedDetails person={person} />}
      {!editing && <div className="person-actions">
        <button type="button" className="text-button" aria-label={`Edit who ${person.name} is to ${companion}`} onClick={() => { setNotice(null); setEditing(true) }}><Pencil aria-hidden="true" />Edit</button>
        {shared && <button type="button" className="text-button" aria-expanded={showDiary} onClick={() => setShowDiary((open) => !open)}><BookOpen aria-hidden="true" />{showDiary ? 'Hide diary' : 'Diary'}</button>}
        <button type="button" className="text-button" onClick={() => setRemoving(true)}><UserMinus aria-hidden="true" />Remove</button>
      </div>}
      {showDiary && diary()}
      {removing && <RemoveShared person={person} companion={companion} onClose={() => setRemoving(false)} onConfirm={() => void remove()} />}
    </div>
  )
}

/** Whose life they are from, or how someone met is known. */
function KnownFrom({ person }: { person: CirclePerson }) {
  const { shared, known } = person
  return <p className="subtle person-from"><UsersRound aria-hidden="true" />
    <span>{shared ? <><CompanionLink id={shared.owner_id} name={shared.owner} />'s {shared.role}</> : known?.how}</span></p>
}

function RemoveShared({ person, companion, onClose, onConfirm }: { person: CirclePerson; companion: string; onClose: () => void; onConfirm: () => void }) {
  return (
    <ConfirmDialog title={`Remove ${person.name} from ${companion}'s life?`} onClose={onClose} actions={<>
      <button type="button" className="button" onClick={onClose}>Cancel</button>
      <button type="button" className="button primary" onClick={onConfirm}>Remove</button>
    </>}>
      <p>{companion} stops knowing {person.name}. {person.shared ? `${person.name} stays in ${person.shared.owner}'s life as they are.` : 'Nothing else about them changes.'} You can add them again later.</p>
    </ConfirmDialog>
  )
}

function SharedDetails({ person }: { person: CirclePerson }) {
  const work = personWork(person)
  return <>
    {work && <p className="subtle">{work}</p>}
    {person.note && <p className="person-note">{person.note}</p>}
  </>
}

/** Who they are to this companion: the one thing changed from here; the rest on their own companion's page (Iris,
 * shared people 3). */
function RoleForm({ person, companion, act, local, onDone }: { person: CirclePerson; companion: string; act: Act; local: (feedback: Feedback) => void; onDone: () => void }) {
  const [role, setRole] = useState(person.role)
  const id = `shared-role-${person.id}`
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (role.trim() === person.role) { onDone(); return }
    const as = role.trim().toLowerCase()
    let room: Room[] = []
    const save = async () => { room = (await api<{ made_room: Room[] }>(`/life/circle/shared/${person.id}`, { role: role.trim() }, 'PUT')).made_room }
    const told = (feedback: Feedback) => local(feedback.tone === 'error' ? feedback
      : { tone: 'info', text: `Saved. ${person.name} is ${companion}'s ${as}.${room.length ? ` ${roomText(room, as)}` : ''}` })
    if (await act(save, '', told)) onDone()
  }
  const shared = person.shared
  return (
    <form className="circle-form" onSubmit={(event) => void submit(event)} aria-label={`Who ${person.name} is to ${companion}`}>
      <RoleField id={id} companion={companion} value={role} onChange={setRole}
        hint={shared && <>To change who they are, open <CompanionLink id={shared.owner_id} name={shared.owner} />'s page.</>} />
      <div className="rename-row circle-form-actions">
        <button type="submit" className="button primary">Save</button>
        <button type="button" className="button quiet" onClick={onDone}>Cancel</button>
      </div>
    </form>
  )
}

interface RoleFieldProps { id: string; companion: string; value: string; onChange: (value: string) => void; required?: boolean; hint?: ReactNode }

function RoleField({ id, companion, value, onChange, required = true, hint }: RoleFieldProps) {
  return (
    <div className="circle-field">
      <label htmlFor={id}>Who they are to {companion}</label>
      <SuggestInput id={id} value={value} options={RELATION_WORDS} maxLength={40} required={required} placeholder="Friend"
        describedBy={hint ? `${id}-hint` : undefined} onChange={onChange} />
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  )
}

/** Adding someone another companion already knows, such as Sarek's wife as Spock's mother, or anyone met: the people on
 * offer, grouped by whose life they are in or who has met them, and who they are to this companion. */
export function SharedForm({ people, companion, act, local, onDone }: { people: ShareablePerson[]; companion: string; act: Act; local: (feedback: Feedback) => void; onDone: () => void }) {
  const [picked, setPicked] = useState('')
  const [role, setRole] = useState('')
  const groups = [...new Set(people.map(groupOf))]
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const person = people.find((item) => item.id === picked)
    if (!person) return
    const as = role.trim() || 'friend'
    let room: Room[] = []
    const add = async () => { room = (await api<{ made_room: Room[] }>('/life/circle/shared', { person_id: person.id, role: as })).made_room }
    if (await act(add, '', (feedback) => local(feedback.tone === 'error' ? feedback : { tone: 'info', text: addedText(person, companion, as, room) }))) onDone()
  }
  return (
    <form className="circle-form" onSubmit={(event) => void submit(event)} aria-label={`Add someone from your world to ${companion}'s life`}>
      <p className="subtle">The same person, not a copy: everything about them stays as it is.</p>
      <div className="circle-field">
        <label htmlFor="shared-person">Who</label>
        <select id="shared-person" value={picked} required autoFocus onChange={(event) => setPicked(event.target.value)}>
          <option value="" disabled>Pick someone</option>
          {groups.map((group) => (
            <optgroup key={group} label={group}>
              {people.filter((person) => groupOf(person) === group).map((person) => <option key={person.id} value={person.id}>{optionText(person)}</option>)}
            </optgroup>
          ))}
        </select>
      </div>
      <RoleField id="shared-role-new" companion={companion} value={role} onChange={setRole} required={false} />
      <div className="rename-row circle-form-actions">
        <button type="submit" className="button primary">Add to {companion}'s life</button>
        <button type="button" className="button quiet" onClick={onDone}>Cancel</button>
      </div>
    </form>
  )
}

/** The heading someone is under in the list: "Sett's life", or "People you've met". */
const groupOf = (person: ShareablePerson) => person.group ?? `${person.owner}'s life`

/** "Lestara (Sett's mother)", or "Yone (Wandering swordsman)" for someone met. */
function optionText(person: ShareablePerson): string {
  const who = person.owner ? `${person.owner}'s ${person.role}` : person.role
  return who ? `${person.full_name} (${who})` : person.full_name
}

type Room = { name: string; pronouns: string }

/** "Ruth is now part of Elias's life too, as their mom. They stay in Anton's. Susana, the mom the app had made, stepped
 * aside. You can bring her back from Show people you removed." (Iris, stepped aside 1) */
function addedText(person: ShareablePerson, companion: string, as: string, room: Room[]): string {
  const added = `${person.name} is now part of ${companion}'s life${person.owner ? ' too' : ''}, as their ${as.toLowerCase()}.${person.owner ? ` They stay in ${person.owner}'s.` : ''}`
  return room.length ? `${added} ${roomText(room, as.toLowerCase())}` : added
}

function roomText(room: Room[], as: string): string {
  const who = room.length === 1 ? objectPronoun(room[0].pronouns) : 'them'
  return `${room.map((item) => item.name).join(' and ')}, the ${as} the app had made, stepped aside. You can bring ${who} back from Show people you removed.`
}

/** "her" for she/her: the second word of the pronouns. */
function objectPronoun(pronouns: string | undefined): string {
  return pronouns?.split('/')[1] || 'them'
}
