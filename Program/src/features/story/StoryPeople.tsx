import { useState } from 'react'
import type { View } from '../../companion'
import type { StoryCompanion, StoryPerson } from '../../types'
import { companionLine, findLine, personLine, usualLine } from './storyText'
import { useStoryAround } from './useStoryAround'
import { draftLine, joinLine } from '../conversation/draft'
import { StartTalking } from '../character/StartTalking'
import { useEraWords } from '../world/useEraWords'
import { say } from '../world/eraWords'

interface Props {
  people: StoryPerson[]; companions: StoryCompanion[]; city: string; canSwitch: boolean
  go: (view: View) => void; onFind: (key: string) => void
  /** Says a line in the story for the user (asking someone out). */
  onSay: (line: string) => void; busy: boolean
  /** Parts ways with a companion who is here, staying put (companion/story_partings.py). */
  onPart: (companionId: string) => void
  /** Unfolded from the start, when the people are what was asked for. */
  open?: boolean
}

/** The people the user can go to in the story: their companions, by where their day has them now, then everyone
 * they have met in it (theirs alone, not the companion's). */
export function StoryPeople({ people, companions, city, canSwitch, go, onFind, onSay, busy, onPart, open }: Props) {
  const words = useEraWords()
  if (!people.length && !companions.length) return null
  // A draft in their chat, as every invitation is.
  const invite = ({ id, invite: to }: StoryCompanion) => {
    if (!to) return
    try { draftLine(window.localStorage, joinLine(to.place, to.home, to.working)) } catch { /* No storage: the chat opens empty. */ }
    go(`chat/${id}`)
    window.setTimeout(() => document.getElementById('composer-text')?.focus(), 0)
  }
  return (
    <details className="story-people" open={open}>
      <summary>{companions.length ? 'People you know' : "People you've met"} ({people.length + companions.length})</summary>
      <ul>
        {companions.map((companion) => (
          <li key={companion.key}>
            <p><strong>{companion.name}</strong></p>
            <p className="subtle">{companionLine(companion, city)}</p>
            {/* Not here: go to them when the story can, or text them. Here, you are face to face: someone you are
              * with can be parted from, and someone you have not said a word to has nothing to part from (Iris). */}
            {companion.here ? companion.with_you && <div className="form-actions">
              <button type="button" className="text-button" disabled={busy} onClick={() => onPart(companion.id)}>Part ways with {companion.name}</button>
            </div> : <div className="form-actions">
              {companion.place && <button type="button" className="text-button" onClick={() => onFind(companion.key)}>Go to {companion.name}</button>}
              {companion.invite && <button type="button" className="text-button" onClick={() => invite(companion)}>Invite {companion.name} {companion.invite.home ? 'over' : 'here'}</button>}
              <button type="button" className="text-button" onClick={() => go(`chat/${companion.id}`)}>{say(words, 'message_to', companion.name)}</button>
            </div>}
          </li>))}
        {people.map((person) => (
          <li key={person.key}>
            <p><strong>{person.name}</strong> <span className="subtle">{person.role}, {person.city}</span></p>
            <p className="subtle">{personLine(person)}</p>
            {usualLine(person) && <p className="subtle">{usualLine(person)}</p>}
            {person.notes.length > 0 && <p className="story-note">{person.notes[person.notes.length - 1]}</p>}
            <div className="form-actions">
              {person.place && !person.here && <button type="button" className="text-button" onClick={() => onFind(person.key)}>Go to {person.first}</button>}
              {person.ask && <button type="button" className="text-button" disabled={busy} onClick={() => onSay(person.ask!.line)}>{person.ask.label}</button>}
              {canStart(person, canSwitch) && <StartTalking townKey={person.key} name={person.first} go={go} page={person.matched ? 'match' : 'cast'} quiet={!person.matched} />}
            </div>
          </li>))}
      </ul>
    </details>
  )
}

/** Whether they can become a companion: not one already, and the page for anyone but a match needs a companion here. */
function canStart(person: StoryPerson, canSwitch: boolean): boolean {
  return !person.companion_id && (person.matched || canSwitch)
}

/** The city's well-known people and the companions' own whom the user has not met yet: where they are now, or when
 * they usually are (companion/story_around.py). Read when it is opened. */
export function PeopleToFind({ count, busy, onFind }: { count: number; busy: boolean; onFind: (key: string) => void }) {
  const [open, setOpen] = useState(false)
  const people = useStoryAround(open).data?.find
  if (!count) return null
  return (
    <details className="story-people" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>People you could meet ({count})</summary>
      <ul>
        {people?.map((person) => (
          <li key={person.key}>
            <p><strong>{person.name}</strong> <span className="subtle">{person.role}</span></p>
            <p className="subtle">{findLine(person)}</p>
            {usualLine(person) && <p className="subtle">{usualLine(person)}</p>}
            {person.place && <div className="form-actions"><button type="button" className="text-button" disabled={busy} onClick={() => onFind(person.key)}>Go to {person.first}</button></div>}
          </li>))}
      </ul>
    </details>
  )
}
