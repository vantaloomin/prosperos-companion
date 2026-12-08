import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Shuffle, Undo2, X } from 'lucide-react'
import { api } from '../../api'
import type { Aim, AimChange, AimsView } from '../../types'
import { FoldRow, SettingRow } from '../../components/Rows'
import { Notice } from '../../components/Feedback'
import { ErrorNotice } from '../../components/ErrorNotice'
import { firstName } from './panelText'
import { AIMS_KEY, AIM_LENGTH, aimDate, aimMeta, aimValue, capital, earlier, latelyLine, pastMeta, stageTip, undoLine } from './aimsText'

type Change = (body: AimChange) => Promise<boolean>

/** What they're working toward (companion/life/aims.py): one long aim, how far along it is and what moved it
 * lately. The app picks it and moves it on; here the player can put it in their own words, ask for another, set how
 * far along it is or clear it, and undo the last of those. Nothing with it Off in Settings > Realism. */
export function WorkingToward({ name }: { name: string }) {
  const client = useQueryClient()
  const query = useQuery({ queryKey: AIMS_KEY, queryFn: () => api<AimsView>('/life/working-toward') })
  const [error, setError] = useState('')
  const view = query.data
  if (query.isError) return <ErrorNotice error={query.error} />
  if (!view?.level) return null
  const change: Change = async (body) => {
    setError('')
    try {
      client.setQueryData(AIMS_KEY, await api<AimsView>('/life/working-toward', body, 'PUT'))
      // An aim that takes money names their savings goal (Today > Money).
      void client.invalidateQueries({ queryKey: ['today', 'money'] })
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That was not saved.')
      return false
    }
  }
  return <AimFold name={firstName(name)} view={view} change={change} error={error} />
}

function AimFold({ name, view, change, error }: { name: string; view: AimsView; change: Change; error: string }) {
  const [writing, setWriting] = useState(false)
  // Undo takes focus when the button that was pressed has gone with the aim it ended.
  const [ended, setEnded] = useState(false)
  const end: Change = async (body) => {
    const done = await change(body)
    if (done) setEnded(true)
    return done
  }
  const aim = view.aim
  return (
    <FoldRow summary="What they're working toward" value={aimValue(view)}>
      <div className="fold-extra aim-lead">
        {aim ? <AimLead aim={aim} /> : <p className="aim-text">{name} isn't working toward anything in particular right now.</p>}
        <div aria-live="polite">
          <UndoLine view={view} focus={ended} onUndo={() => { setEnded(false); void change({ restore: view.undo ?? undefined }) }} />
          {error && <Notice tone="error">{error}</Notice>}
        </div>
      </div>
      {aim && <StageRow aim={aim} stages={view.stages} end={end} />}
      <div className="fold-extra">
        {aim && <Lately aim={aim} />}
        {writing
          ? <OwnWords aim={aim} change={change} onDone={() => setWriting(false)} />
          : <Actions aim={aim} end={end} onWrite={() => setWriting(true)} />}
      </div>
      <Before view={view} />
    </FoldRow>
  )
}

/** "They let go of running a marathon. Undo", for the aim the player ended today. */
function UndoLine({ view, focus, onUndo }: { view: AimsView; focus: boolean; onUndo: () => void }) {
  const line = undoLine(view)
  if (!line) return null
  return <p className="aim-undo" role="status"><span>{line}</span><UndoButton focus={focus} onUndo={onUndo} /></p>
}

/** How far along it is, to set by hand; the last stage is having got there, which ends it. */
function StageRow({ aim, stages, end }: { aim: Aim; stages: string[]; end: Change }) {
  return (
    <SettingRow label="How far along" tip={stageTip(aim)}>
      {(id) => (
        <select id={id} value={aim.stage} onChange={(event) => void end({ stage: Number(event.target.value) })}>
          {stages.map((text, index) => <option key={text} value={index}>{capital(text)}</option>)}
        </select>
      )}
    </SettingRow>
  )
}

/** What moved it lately, newest first. */
function Lately({ aim }: { aim: Aim }) {
  if (!aim.lately.length) return null
  return (
    <dl className="pet-recent">{aim.lately.slice(0, 3).map((step) => (
      <div key={`${step.on}-${step.kind}-${step.text}`}><dt><time dateTime={step.on}>{aimDate(step.on)}</time></dt><dd>{latelyLine(step)}</dd></div>
    ))}</dl>
  )
}

function Actions({ aim, end, onWrite }: { aim: Aim | null; end: Change; onWrite: () => void }) {
  return (
    <div className="person-actions aim-actions">
      <button type="button" className="text-button" onClick={onWrite}><Pencil aria-hidden="true" />{aim ? 'Rewrite' : 'Say what it is'}</button>
      <button type="button" className="text-button" onClick={() => void end({ another: true })}><Shuffle aria-hidden="true" />{aim ? 'Pick another' : 'Pick one for them'}</button>
      {aim && <button type="button" className="text-button" onClick={() => void end({ clear: true })}><X aria-hidden="true" />Clear it</button>}
    </div>
  )
}

/** The aims before this one and how each ended. */
function Before({ view }: { view: AimsView }) {
  const before = earlier(view)
  if (!before.length) return null
  return (
    <div className="aim-before">
      <FoldRow nested summary={<span className="subtle">Before this ({before.length})</span>}>
        <ul>
          {before.map((past) => <li key={past.id}>{capital(past.text)} <span className="subtle">· {pastMeta(past)}</span></li>)}
        </ul>
      </FoldRow>
    </div>
  )
}

/** The aim in words, then its kind and since when. */
function AimLead({ aim }: { aim: Aim }) {
  return <>
    <p className="aim-text">{capital(aim.text)}</p>
    <p className="subtle aim-meta">{aimMeta(aim).join(' · ')}</p>
  </>
}

/** The aim in the player's words: it keeps how far along it is; with none, this becomes it. */
function OwnWords({ aim, change, onDone }: { aim: Aim | null; change: Change; onDone: () => void }) {
  const [text, setText] = useState(aim?.text ?? '')
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { input.current?.focus() }, [])
  const save = async (event: FormEvent) => {
    event.preventDefault()
    const clean = text.trim()
    if (!clean || clean === aim?.text) return onDone()
    if (await change({ text: clean })) onDone()
  }
  const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') { event.preventDefault(); onDone() } }
  return (
    <form className="rename-form aim-form" onSubmit={(event) => void save(event)} onKeyDown={escape}>
      <label htmlFor="aim-own-words">What they're working toward</label>
      <input autoComplete="off" ref={input} id="aim-own-words" value={text} maxLength={AIM_LENGTH} placeholder="Running a marathon, a place of their own" onChange={(event) => setText(event.target.value)} />
      <div className="rename-row">
        <button type="submit" className="button primary">Save</button>
        <button type="button" className="button quiet" onClick={onDone}>Cancel</button>
      </div>
    </form>
  )
}

function UndoButton({ focus, onUndo }: { focus: boolean; onUndo: () => void }) {
  const button = useRef<HTMLButtonElement>(null)
  useEffect(() => { if (focus) button.current?.focus() }, [focus])
  return <button ref={button} type="button" className="text-button" onClick={onUndo}><Undo2 aria-hidden="true" />Undo</button>
}
