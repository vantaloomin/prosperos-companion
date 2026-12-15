import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { FileText } from 'lucide-react'
import { useNote } from './useNote'
import { NOTE_LIMIT, NOTE_SWITCH, noteLook, type Look } from './noteState'
import { ErrorNotice } from '../../components/ErrorNotice'
import { InfoTip } from '../../components/InfoTip'

const COUNT_FROM = 800
const PHONE = '(max-width: 720px)'
const SPOKEN: Record<Look, string> = { off: 'empty', on: 'on', paused: 'off' }
const RETRO: Record<Look, string> = { off: '[note]', on: '[note on]', paused: '[note off]' }

/** The note button left of the message box (the story's), and the note itself: a tray pulled up over the bottom of
 * the chat on a computer, a sheet from the bottom of the screen on a phone. What is typed saves itself. A chat
 * opens the same tray from its composer's + menu instead (Composer.tsx). */
export function AuthorsNote({ chat, story = false }: { chat: string; story?: boolean }) {
  const note = useNote(chat)
  const button = useRef<HTMLButtonElement>(null)
  const [open, setOpen] = useState(false)
  const look = noteLook(note.text, note.enabled)
  const first = note.text.trim().split('\n')[0]
  return <>
    <button ref={button} type="button" className="button composer-note" data-state={look} aria-expanded={open} aria-controls={`note-${chat}`}
      aria-label={`Author's note, ${SPOKEN[look]}`} title={look === 'off' ? "Author's note" : `Author's note: ${first.slice(0, 60)}${first.length > 60 ? '…' : ''}`}
      onClick={() => setOpen(!open)}>
      <FileText aria-hidden="true" /><span className="note-retro" aria-hidden="true">{RETRO[look]}</span>
    </button>
    <NoteTray chat={chat} story={story} note={note} open={open} onClosed={(away) => { setOpen(false); if (!away) button.current?.focus({ preventScroll: true }) }} />
  </>
}

type NoteControl = ReturnType<typeof useNote>

/** Whether a press landed outside the tray and off the button that opens it (`aria-controls` names the tray). */
function pressedOutside(target: EventTarget | null, tray: HTMLElement | null, id: string): boolean {
  if (!(target instanceof Element) || !tray) return false
  return !tray.contains(target) && !target.closest(`[aria-controls="${id}"]`)
}

/** `onClosed(away)`: `away` when a press somewhere else closed it, so the cursor stays where that press put it. */
interface TrayProps { chat: string; story?: boolean; note: NoteControl; open: boolean; onClosed: (away: boolean) => void }

/** The note's tray, shown while `open`; closing it (Escape, Done, a click outside, or `open` going false: the
 * story's note button pressed again) calls `onClosed`. */
export function NoteTray({ chat, story = false, note, open, onClosed }: TrayProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const away = useRef(false)
  const close = () => { dialog.current?.close() }
  useEffect(() => {
    const element = dialog.current
    if (!element || open === element.open) return
    // Closed by whoever opened it: since 1.3 the story's button only said so and the tray stayed (a tester, 1.6.1).
    if (!open) { element.close(); return }
    if (window.matchMedia(PHONE).matches) element.showModal(); else element.show()
    const box = area.current
    if (box) { box.focus({ preventScroll: true }); box.setSelectionRange(box.value.length, box.value.length) }
  }, [open])
  useEffect(() => {
    if (!open) return
    // The tray on a computer is not modal, so Escape and a click outside it are ours to handle. A press on the
    // button that opened it is that button's own to answer (it closes the tray), or the tray would open again.
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') { event.preventDefault(); close() } }
    const outside = (event: PointerEvent) => { if (pressedOutside(event.target, dialog.current, `note-${chat}`)) { away.current = true; close() } }
    document.addEventListener('keydown', escape)
    document.addEventListener('pointerdown', outside)
    return () => { document.removeEventListener('keydown', escape); document.removeEventListener('pointerdown', outside) }
  }, [open, chat])
  // The box grows with the note (up to its maximum height in styles.css), so a long note reads whole.
  useLayoutEffect(() => {
    const box = area.current
    if (!box || !open) return
    box.style.height = 'auto'
    box.style.height = `${box.scrollHeight + box.offsetHeight - box.clientHeight}px`
  }, [note.text, open])
  return (
    <dialog ref={dialog} id={`note-${chat}`} className="note-tray" aria-label="Author's note"
      onClose={() => { note.flush(); onClosed(away.current); away.current = false }}
      onClick={(event) => { if (event.target === event.currentTarget) close() }}>
      <div className="note-body">
        <span className="note-grabber phone-only" aria-hidden="true" />
        <div className="note-head">
          <span className="note-title"><strong>Author's note</strong><InfoTip id={`note-help-${chat}`} label="Author's note" text={story ? 'This story only. Sent with every narration, never saved as a message or memory.' : 'This chat only. Sent with every reply, never saved as a message or memory.'} /></span>
          <label className="note-switch"><input type="checkbox" role="switch" checked={note.enabled} onChange={(event) => note.change(note.text, event.target.checked, true)} /> {NOTE_SWITCH}</label>
        </div>
        <label className="visually-hidden" htmlFor={`note-text-${chat}`}>Author's note for this chat</label>
        <textarea ref={area} id={`note-text-${chat}`} className={note.enabled ? undefined : 'note-unused'} value={note.text} maxLength={NOTE_LIMIT} rows={4} aria-describedby={`note-help-${chat}`}
          placeholder={story ? 'Steer every narration in this story' : 'Steer every reply in this chat'}
          onChange={(event) => note.change(event.target.value, note.enabled)} />
        {note.text.length > COUNT_FROM && <span className="note-count subtle" aria-live="polite">{note.text.length} / {NOTE_LIMIT}</span>}
        {note.error instanceof Error && <ErrorNotice error={note.error} />}
        <div className="note-foot">
          <button type="button" className="text-button note-clear" disabled={!note.text} onClick={() => { note.change('', note.enabled, true); area.current?.focus() }}>Clear</button>
          <button type="button" className="button primary note-done" onClick={close}>Done</button>
        </div>
      </div>
    </dialog>
  )
}
