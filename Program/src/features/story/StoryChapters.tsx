import { useState } from 'react'
import type { StoryChapter, StoryPerson } from '../../types'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { ExportLinks } from '../chats/ExportLinks'
import { chapterWhen, lineTime } from './storyText'
import { CLEAR_START_OVER_INTRO, clearLabel, endedChapter, startOverChoices } from './startOverText'
import { StartOverDialog, StartOverList } from './StoryStartOver'
import { usePicked } from './usePicked'

/** The Story is one ongoing story, in chapters (companion/story_chapters.py). A chapter's number and when it began
 * stand above its first line, once there is more than one chapter: a book with one chapter needs no number (Iris).
 * One waiting for its first line stands at the end and says nothing was lost; the user's own can be taken back
 * until something is said in it. */
export function ChapterHeading({ chapter, onUndo, onStartOver }: { chapter: StoryChapter; onUndo?: () => void; onStartOver?: () => void }) {
  return (
    <div className="story-chapter" id={`story-chapter-${chapter.number}`}>
      <h2>Chapter {chapter.number}</h2>
      <p>{chapterWhen(chapter.local_time)}</p>
      {chapter.by && <p>The same story goes on. Everything before it still happened.
        {chapter.by === 'asked' && onUndo && <> <button type="button" className="text-button" onClick={onUndo}>Undo</button></>}</p>}
      {/* Where a chapter ends, the user can start over with someone they met (StoryStartOver.tsx). */}
      {chapter.by && onStartOver && <p><button type="button" className="text-button" onClick={onStartOver}>Start over with someone…</button></p>}
    </div>
  )
}

interface NextProps { chapter: StoryChapter; people: StoryPerson[]; onUndo: () => void; onStartOver: (keys: string[]) => Promise<unknown> }

/** The chapter waiting for its first line. Everyone met stays, and nothing asks: one quiet link under the heading
 * lets the user start over with someone, where a chapter ends. */
export function NextChapter({ chapter, people, onUndo, onStartOver }: NextProps) {
  const [choosing, setChoosing] = useState(false)
  const anyone = startOverChoices(people).length > 0
  return (<>
    <ChapterHeading chapter={chapter} onUndo={onUndo} onStartOver={anyone ? () => setChoosing(true) : undefined} />
    {choosing && <StartOverDialog people={people} chapter={endedChapter(chapter)} onClose={() => setChoosing(false)} onStartOver={onStartOver} />}
  </>)
}

/** "8:06 PM" under the user's line and after the app's lines: the hour it was there, on the city's clock as the
 * scene's own time is. A reply comes moments after its line, so it shows none (Iris): pointing at it says when. */
export function LineTime({ at, began }: { at: string; began?: string }) {
  return <time className="story-time" dateTime={at}>{lineTime(at, began)}</time>
}

interface FooterProps {
  empty: boolean; waiting: boolean; busy: boolean; onChapter: () => void
  /** The people met and the chapter waiting, for starting over with some of them as the pages go. */
  people: StoryPerson[]; next: StoryChapter | null; onClear: (startOver: string[]) => Promise<void>
}

/** Under the box: keep a copy, start a new chapter (nothing is cleared), or clear the written pages. */
export function StoryFooter({ empty, waiting, busy, onChapter, people, next, onClear }: FooterProps) {
  const [asking, setAsking] = useState(false)
  if (empty) return null
  return (
    <div className="story-footer">
      <ExportLinks target={{ kind: 'story' }} />
      {!waiting && <button type="button" className="text-button" disabled={busy} onClick={onChapter}>Start a new chapter</button>}
      <button type="button" className="text-button" onClick={() => setAsking(true)}>Clear the pages…</button>
      {asking && <ClearPages people={people} chapter={endedChapter(next)} onClose={() => setAsking(false)} onClear={onClear} />}
    </div>
  )
}

interface ClearProps { people: StoryPerson[]; chapter: number | null; onClose: () => void; onClear: (startOver: string[]) => Promise<void> }

/** Only the pages go, and everyone met stays. Folded under that: starting over with some of them too, nobody picked. */
function ClearPages({ people, chapter, onClose, onClear }: ClearProps) {
  const [choosing, setChoosing] = useState(false)
  const [picked, toggle] = usePicked()
  return (
    <ConfirmDialog title="Clear the story's pages?" onClose={onClose} actions={<>
      <button type="button" className="button" onClick={onClose}>Cancel</button>
      <button type="button" className="button danger" onClick={() => void onClear(picked).then(onClose)}>{clearLabel(picked.length)}</button>
    </>}>
      <p>Every chapter written so far is removed for good.</p>
      <p>Only the pages go. The people you&apos;ve met still know you, your time with companions still counts, and you stay where you are.</p>
      {startOverChoices(people).length > 0 && (choosing
        ? <><p>{CLEAR_START_OVER_INTRO}</p><StartOverList people={people} chapter={chapter} picked={picked} onToggle={toggle} /></>
        : <p><button type="button" className="text-button" onClick={() => setChoosing(true)}>Also start over with some people…</button></p>)}
      <p className="subtle">To keep a copy, export it first:</p>
      <p className="form-actions"><ExportLinks target={{ kind: 'story' }} /></p>
    </ConfirmDialog>
  )
}
