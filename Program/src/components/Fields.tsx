import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'
import { InfoTip } from './InfoTip'
import { bounded } from './numberBounds'
import { SuggestInput } from './SuggestInput'

/** Help for a control: `hint` shows under it, `tip` sits behind a "?" next to its label. Both are read out with it.
 * `action` sits at the end of the label's line, such as the pen that helps write the field. */
interface Help { hint?: ReactNode; tip?: string; action?: ReactNode }
interface FieldProps extends Help { label: string; labelHidden?: boolean; children: (id: string, describedBy?: string) => ReactNode }

function joinIds(...ids: (string | false | undefined)[]) {
  return ids.filter(Boolean).join(' ') || undefined
}

/** A labelled control with an optional hint and tip read out with it. `labelHidden` keeps the label for screen
 * readers only, where a dialog's title already says it. */
export function Field({ label, labelHidden, hint, tip, action, children }: FieldProps) {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const tipId = tip ? `${id}-tip` : undefined
  return (
    <div className="field">
      <span className={labelHidden ? 'label-row visually-hidden' : 'label-row'}><label htmlFor={id}>{label}</label>{tip && tipId && <InfoTip id={tipId} label={label} text={tip} />}{action}</span>
      {children(id, joinIds(hintId, tipId))}
      {hint && <small id={hintId}>{hint}</small>}
    </div>
  )
}

/** Browsers without `field-sizing` (styles.css) get the height of the text set by hand. */
function useFit(on: boolean, value: string) {
  const box = useRef<HTMLTextAreaElement>(null)
  useLayoutEffect(() => {
    const element = box.current
    if (!on || !element || CSS.supports('field-sizing', 'content')) return
    element.style.height = 'auto'
    element.style.height = `${element.scrollHeight + element.offsetHeight - element.clientHeight}px`
  }, [on, value])
  return box
}

interface TextAreaProps extends Help { label: string; value: string; onChange: (value: string) => void; onBlur?: () => void; rows?: number; maxLength?: number; placeholder?: string; grows?: boolean; fits?: boolean; labelHidden?: boolean }

/** `grows` makes it two lines tall, growing with its text (or placeholder) to about five.
 * `fits` starts `rows` tall and shows all of its text, however long. */
export function TextArea({ label, labelHidden, hint, tip, action, value, onChange, onBlur, rows = 3, maxLength, placeholder, grows, fits }: TextAreaProps) {
  const box = useFit(!!fits, value)
  return <Field label={label} labelHidden={labelHidden} hint={hint} tip={tip} action={action}>{(id, describedBy) => <textarea ref={box} id={id} rows={grows ? 2 : rows} className={grows ? 'grows' : fits ? 'fits' : undefined} style={fits ? { minHeight: `calc(${rows}lh + 22px)` } : undefined} value={value} maxLength={maxLength} placeholder={placeholder} aria-describedby={describedBy} onChange={(event) => onChange(event.target.value)} onBlur={onBlur} />}</Field>
}

interface TextInputProps extends Help { label: string; value: string; onChange: (value: string) => void; onBlur?: () => void; required?: boolean; maxLength?: number; suggestions?: string[]; type?: string; inputMode?: 'numeric'; placeholder?: string; min?: number; max?: number; step?: number }

/** With `min` or `max`, a number box keeps what is typed inside that range. Text boxes keep the browser's memory of
 * past entries out: a page's ids repeat across screens, so it offers words typed for someone else. `suggestions`
 * are the app's own, offered in its own list. `onBlur` runs on leaving the box and on Enter, where that saves it. */
export function TextInput({ label, hint, tip, action, value, onChange, onBlur, required, maxLength, suggestions, type = 'text', inputMode, placeholder, min, max, step }: TextInputProps) {
  const leave = () => { const fixed = bounded(value, min, max, true); if (fixed !== value) onChange(fixed); onBlur?.() }
  if (suggestions) return <Field label={label} hint={hint} tip={tip} action={action}>{(id, describedBy) => <SuggestInput id={id} value={value} options={suggestions} required={required} maxLength={maxLength} placeholder={placeholder} describedBy={describedBy} onChange={onChange} />}</Field>
  return <Field label={label} hint={hint} tip={tip} action={action}>{(id, describedBy) => <input id={id} type={type} inputMode={inputMode} value={value} required={required} maxLength={maxLength} placeholder={placeholder} autoComplete={type === 'password' ? undefined : 'off'} min={min} max={max} step={step} aria-describedby={describedBy} onChange={(event) => onChange(bounded(event.target.value, min, max))} onBlur={leave} onKeyDown={onBlur && ((event) => { if (event.key === 'Enter') onBlur() })} />}</Field>
}

interface ToggleProps extends Help { label: string; checked: boolean; onChange: (checked: boolean) => void; disabled?: boolean; children?: ReactNode }

/** A switch; `children` sit under its hint, in the same column. */
export function Toggle({ label, hint, tip, checked, onChange, disabled, children }: ToggleProps) {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const tipId = tip ? `${id}-tip` : undefined
  return (
    <div className="toggle">
      <input id={id} type="checkbox" checked={checked} disabled={disabled} aria-describedby={joinIds(hintId, tipId)} onChange={(event) => onChange(event.target.checked)} />
      <div className="toggle-text">
        <span className="label-row"><label htmlFor={id}>{label}</label>{tip && tipId && <InfoTip id={tipId} label={label} text={tip} />}</span>
        {hint && <small id={hintId}>{hint}</small>}
        {children}
      </div>
    </div>
  )
}
