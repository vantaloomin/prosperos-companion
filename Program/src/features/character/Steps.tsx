import { useEffect, useState, type FormEvent, type MouseEvent } from 'react'
import { CloudRain, HeartCrack, Pencil, Undo2 } from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import { COMPANION_KEY } from '../../companion'
import type { StepsView } from '../../types'
import { FoldRow, SettingRow, SwitchRow } from '../../components/Rows'
import { Notice } from '../../components/Feedback'
import { ErrorNotice } from '../../components/ErrorNotice'
import { WhyItWent } from '../today/WhyItWent'
import { firstName } from './panelText'
import { Wedding } from './WeddingPlan'
import { STEPS_KEY, apartStep, askText, canDate, dateLabel, howText, movingText, newcomerText, ownAnswerLabel, pendingStepText, plannedText, rollLabel, stepDate } from './stepsText'
import { apartHint, apartSummary, BREAKUP_KEY, breakupLine, endedStep, isApart, mendLabel, mendedText, standsLabel, type BreakupView } from './breakupText'
import { UNDO_MS } from '../profile/roughPatchText'

/** Where you and them stand (companion/life/steps.py): one plain line, the steps so far, what came up lately and,
 * for a friend, the "just friends" lock. The app moves it on; the user can set it here. Nothing for a mentor or family. */
export function Steps({ name }: { name: string }) {
  const client = useQueryClient()
  const query = useQuery({ queryKey: STEPS_KEY, queryFn: () => api<StepsView>('/life/steps') })
  const breakup = useQuery({ queryKey: BREAKUP_KEY, queryFn: () => api<BreakupView>('/life/breakup') })
  const [error, setError] = useState('')
  const view = query.data
  if (query.isError) return <ErrorNotice error={query.error} />
  if (!view?.ladder) return null
  const save = async (change: StepsChange) => {
    setError('')
    try {
      client.setQueryData(STEPS_KEY, await api<StepsView>('/life/steps', change, 'PUT'))
      void client.invalidateQueries({ queryKey: COMPANION_KEY })
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'That was not saved.') }
  }
  return <StepsFold name={name} view={view} breakup={breakup.data} save={save} error={error} />
}

/** The fold's value: the step you are at, or where you stand while apart. */
function stepsValue(view: StepsView, breakup: BreakupView | undefined): string | undefined {
  return isApart(breakup) ? standsLabel(breakup) : view.ladder_steps?.find((item) => item.step === view.step)?.label
}

/** The plain line about where you stand, and the breakup line while you are apart. */
function StepsLead({ name, view, breakup }: { name: string; view: StepsView; breakup: BreakupView | undefined }) {
  const line = isApart(breakup) ? apartSummary(breakup) : view.text
  if (!line && !breakup) return null
  return <div className="fold-extra">{line && <p className="steps-line">{line}</p>}<BreakupLine name={name} view={breakup} /></div>
}

/** What the panel saves: the step, the "just friends" lock, or the day a step happened (`dated` and `on`). */
interface StepsChange { step?: string; just_friends?: boolean; dated?: string; on?: string }
interface FoldProps { name: string; view: StepsView; breakup: BreakupView | undefined; save: (change: StepsChange) => Promise<void>; error: string }

/** One fold row: "You and Maya" with the step you are at as its value. */
function StepsFold({ name, view, breakup: breakupView, save, error }: FoldProps) {
  const breakup = { data: breakupView }
  const who = firstName(name)
  // On a break or broken up (companion/life/breakups.py) the summary says so, and the steps wait.
  const apart = isApart(breakup.data)
  const hint = apartHint(breakup.data) ||
    `Picked and moved on by the app, as ${who} brings things up and you answer. Set it yourself any time; moving it back takes the later steps back. The pencil beside a step changes its date.`
  return (
    <FoldRow summary={`You and ${who}`} value={stepsValue(view, breakup.data)}>
      <StepsLead name={name} view={view} breakup={breakup.data} />
      <SettingRow label={standsLabel(breakup.data)} tip={hint}>
        {(id) => (
          <select id={id} value={view.step} disabled={apart} onChange={(event) => void save({ step: event.target.value })}>
            {view.ladder_steps?.map((item) => <option key={item.step} value={item.step}>{item.label}</option>)}
          </select>
        )}
      </SettingRow>
      {view.can_fall && (
        <SwitchRow label="Just friends" checked={view.just_friends} disabled={apart} onChange={(just_friends) => void save({ just_friends })}
          tip={`On: ${who} stays a friend. Off: a close friend can fall for you now and then, if Friends can fall for you is on in Settings > Realism.`} />
      )}
      <div className="fold-extra" id="steps">
        <StepsSoFar view={view} name={name} ended={endedStep(breakup.data, name) || apartStep(view, name)} save={apart ? undefined : save} />
        <Wedding name={name} />
        {error && <Notice tone="error">{error}</Notice>}
      </div>
    </FoldRow>
  )
}

/** The Living together step's detail: where you live together, or the move planned. Waiting on the user to move cities,
 * it links to where they change it: their persona's home on Worlds. */
function MovingLine({ moving, name }: { moving: NonNullable<StepsView['moving_in']>; name: string }) {
  const change = (event: MouseEvent) => {
    event.preventDefault()
    window.history.pushState({ focus: 'persona-home' }, '', '#worlds')
    window.dispatchEvent(new PopStateEvent('popstate', { state: { focus: 'persona-home' } }))
  }
  return (
    <div className="steps-detail">
      <p>{movingText(moving, name)}{moving.status === 'waiting' && moving.plan === 'you' && !moving.joins && <> <a className="text-button inline" href="#worlds" onClick={change}>Change your home city</a> when you're ready.</>}</p>
      {moving.consequence_id && <WhyItWent id={moving.consequence_id} settled={moving.status === 'moved'} />}
      {moving.rolls?.map((roll) => roll.consequence_id && <WhyItWent key={roll.name} id={roll.consequence_id} summary={rollLabel(roll)} />)}
      {moving.newcomers?.map((newcomer) => (
        <div key={newcomer.name} className="steps-newcomer">
          <p>{newcomerText(newcomer, name)}</p>
          {newcomer.consequence_id && <WhyItWent id={newcomer.consequence_id} summary={ownAnswerLabel(newcomer, name)} />}
        </div>
      ))}
    </div>
  )
}

/** Moving into a home you share with another partner, not yet moved: Living together isn't so yet. */
function pending(view: StepsView): boolean {
  return Boolean(view.moving_in?.joins && view.moving_in.status !== 'moved')
}

/** A step's date; Living together, once moved into a shared home, dates from the move. */
function stepDay(item: NonNullable<StepsView['steps']>[number], view: StepsView): string {
  return item.step === 'moving_in' && view.moving_in?.joins && view.moving_in.moved_on ? view.moving_in.moved_on : item.on
}

/** The day a step happened, in the user's words: the app only knows the day it heard ("a couple since last night"
 * read as since today, a tester on 1.6.0). The steps stay in order, so the others move with it where they must. */
function StepDateForm({ item, today, save, close }: { item: NonNullable<StepsView['steps']>[number]; today: string | undefined; save: (change: StepsChange) => Promise<void>; close: () => void }) {
  const [day, setDay] = useState(item.how === 'history' ? '' : item.on)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (day && (day !== item.on || item.how === 'history')) void save({ dated: item.step, on: day })
    close()
  }
  return (
    <form className="rename-row step-date-form" onSubmit={submit}>
      <label className="visually-hidden" htmlFor={`step-date-${item.step}`}>When: {item.label}</label>
      <input id={`step-date-${item.step}`} type="date" value={day} max={today} required autoFocus onChange={(event) => setDay(event.target.value)} />
      <button type="submit" className="button primary">Save</button>
      <button type="button" className="button quiet" onClick={close}>Cancel</button>
    </form>
  )
}

type Reached = NonNullable<StepsView['steps']>[number]
type Save = (change: StepsChange) => Promise<void>

/** A step's name with its date and who moved it there; Living together that waits on a move is muted. */
function StepName({ item, view, name }: { item: Reached; view: StepsView; name: string }) {
  if (item.step === 'moving_in' && pending(view)) return <><strong className="step-pending">{item.label}</strong> <span className="subtle">· {pendingStepText(view.moving_in!)}</span></>
  const when = item.how === 'history' ? howText(item.how, name) : `${stepDate(stepDay(item, view))} · ${howText(item.how, name)}`
  return <><strong>{item.label}</strong> <span className="subtle">{when}</span></>
}

/** One step so far, with a pencil for its date where the user can say when it happened (`save`). */
function StepRow({ item, view, name, save }: { item: Reached; view: StepsView; name: string; save?: Save }) {
  const [dating, setDating] = useState(false)
  const dated = save && canDate(view, item.step) && !(item.step === 'moving_in' && pending(view))
  return (
    <li>
      <StepName item={item} view={view} name={name} />
      {dated && !dating && (
        <button type="button" className="icon-button step-date-edit" aria-label={dateLabel(item.label)} title={dateLabel(item.label)} onClick={() => setDating(true)}><Pencil aria-hidden="true" /></button>
      )}
      {dated && dating && <StepDateForm item={item} today={view.today} save={save} close={() => setDating(false)} />}
      {item.step === 'moving_in' && view.moving_in && <MovingLine moving={view.moving_in} name={name} />}
    </li>
  )
}

/** Whether the steps are listed: more than one, a breakup under them, or a single one the user can date. Someone only
 * just met has no step to date yet ("Just met", "Getting to know each other"). */
function listed(view: StepsView, ended: string, save: Save | undefined): boolean {
  if (!view.steps?.length) return false
  if (view.steps.length > 1 || ended) return true
  return Boolean(save) && view.label === view.steps[0].label
}

/** The steps so far with their dates, what came up lately and (with odds shown) what is planned. `save` (not while
 * apart) puts a pencil beside each step of the ladder, to say when it happened. */
function StepsSoFar({ view, name, ended, save }: { view: StepsView; name: string; ended: string; save?: Save }) {
  return <>
    {view.steps && listed(view, ended, save) && (
      <ol className="steps-list">
        {view.steps.map((item) => <StepRow key={item.step} item={item} view={view} name={name} save={save} />)}
        {ended && <li className="step-ended subtle">{ended}</li>}
      </ol>
    )}
    {view.asks && view.asks.length > 0 && (
      <details className="wardrobe-group">
        <summary>What came up lately <span className="subtle">({view.asks.length})</span></summary>
        <ul className="plain-list">
          {view.asks.map((ask) => (
            <li key={ask.id}>
              <p><span className="subtle">{stepDate(ask.on)} · </span>{askText(ask, name)}</p>
              {ask.consequence_id && <WhyItWent id={ask.consequence_id} />}
            </li>
          ))}
        </ul>
      </details>
    )}
    {view.planned && (
      <div className="steps-planned">
        <p className="subtle">{plannedText(view.planned, name)}</p>
        {view.planned.consequence_id && <WhyItWent id={view.planned.consequence_id} />}
      </div>
    )}
  </>
}

/** Breaks and breakups (companion/life/breakups.py): "Things are strained", "They're thinking about a break", a break or
 * the breakup, with "Why it went this way" for each roll (Hidden values > odds) and the override, with Undo after. */
function BreakupLine({ name, view }: { name: string; view: BreakupView | undefined }) {
  const client = useQueryClient()
  const [mended, setMended] = useState<{ id: string; text: string } | null>(null)
  useEffect(() => {
    if (!mended) return
    const timer = window.setTimeout(() => setMended(null), UNDO_MS)
    return () => window.clearTimeout(timer)
  }, [mended])
  const act = async (id: string, action: 'mend' | 'undo', text = '') => {
    client.setQueryData(BREAKUP_KEY, await api<BreakupView>(`/life/breakup/${id}/${action}`, {}))
    setMended(action === 'mend' ? { id, text } : null)
    void client.invalidateQueries({ queryKey: STEPS_KEY })
  }
  if (mended) return (
    <p className="breakup-line" role="status" aria-live="polite">
      <span>{mended.text}</span>
      <button type="button" className="text-button" onClick={() => void act(mended.id, 'undo')}><Undo2 aria-hidden="true" />Undo</button>
    </p>
  )
  const line = breakupLine(view, name)
  if (!view?.id || !line.status) return null
  const Glyph = view.stage === 'ended' ? HeartCrack : CloudRain
  const id = view.id
  return (
    <div className="breakup-block">
      <div className="breakup-line">
        <Glyph aria-hidden="true" />
        <p className="breakup-text">{line.status}{line.detail && <small className="subtle">{line.detail}</small>}</p>
        {view.mendable && <button type="button" className="text-button" onClick={() => void act(id, 'mend', mendedText(view))}>{mendLabel(view)}</button>}
      </div>
      {view.odds.map((odds) => <WhyItWent key={odds} id={odds} />)}
    </div>
  )
}
