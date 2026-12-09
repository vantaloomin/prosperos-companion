import type { StoryPerson } from '../../types'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Notice } from '../../components/Feedback'
import { START_OVER_INTRO, startOverChoices, startOverGroups, startOverLabel, startOverLine, strangersText } from './startOverText'
import { usePicked } from './usePicked'

interface ListProps { people: StoryPerson[]; chapter: number | null; picked: string[]; onToggle: (key: string) => void }

/** The people the user can start over with (companion/story_forget.py), the ones from the chapter that just ended
 * first. A companion is never in it. */
export function StartOverList({ people, chapter, picked, onToggle }: ListProps) {
  return (
    <div className="start-over-list">
      {startOverGroups(startOverChoices(people), chapter).map(([heading, group]) => (
        <fieldset key={heading}>
          {heading ? <legend>{heading}</legend> : <legend className="visually-hidden">People you&apos;ve met</legend>}
          {group.map((person) => (
            <label key={person.key} className="checkbox-row">
              <input type="checkbox" checked={picked.includes(person.key)} onChange={() => onToggle(person.key)} />
              <span><strong>{person.name}</strong><small>{startOverLine(person)}</small></span>
            </label>))}
        </fieldset>))}
    </div>
  )
}

interface DialogProps { people: StoryPerson[]; chapter: number | null; onClose: () => void; onStartOver: (keys: string[]) => Promise<unknown> }

/** The checklist by itself, from where a chapter ends. */
export function StartOverDialog({ people, chapter, onClose, onStartOver }: DialogProps) {
  const [picked, toggle] = usePicked()
  // Not a red button: Undo takes it back until the story goes on (Iris).
  return (
    <ConfirmDialog title="Start over with…" onClose={onClose} actions={<>
      <button type="button" className="button" onClick={onClose}>Cancel</button>
      <button type="button" className="button primary" disabled={!picked.length} onClick={() => void onStartOver(picked).then(onClose)}>{startOverLabel(picked.length)}</button>
    </>}>
      <p>{START_OVER_INTRO}</p>
      <StartOverList people={people} chapter={chapter} picked={picked} onToggle={toggle} />
    </ConfirmDialog>
  )
}

/** After starting over with someone: who, and Undo until the story goes on. */
export function Strangers({ people, busy, onUndo }: { people: { key: string; name: string }[]; busy: boolean; onUndo: () => void }) {
  if (!people.length) return null
  return (
    <div className="story-notice">
      <Notice action={<button type="button" className="text-button" disabled={busy} onClick={onUndo}>Undo</button>}>{strangersText(people)}</Notice>
    </div>
  )
}
