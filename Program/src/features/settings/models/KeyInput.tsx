import { useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { Field } from '../../../components/Fields'
import { KEY_PAGES } from './recommended'
import type { Provider } from './types'

interface Props { provider: Provider; value: string; onChange: (value: string) => void; onBlur?: () => void; error?: string; optional?: boolean; tip?: string }

/** An API key: hidden with a way to look at it, where to get one beside its label, and what is wrong with it right
 * under it. */
export function KeyInput({ provider, value, onChange, onBlur, error, optional, tip }: Props) {
  const [shown, setShown] = useState(false)
  const page = KEY_PAGES[provider]
  return <div className="key-input">
    <Field label={optional ? 'API key (optional)' : 'API key'} tip={tip} action={page && <a className="text-button key-page" href={page} target="_blank" rel="noreferrer">Get a key</a>}>{(id, describedBy) => <span className="key-box">
      <input id={id} type={shown ? 'text' : 'password'} autoComplete="off" spellCheck={false} maxLength={4000} value={value} aria-invalid={!!error} aria-describedby={[describedBy, error && `${id}-error`].filter(Boolean).join(' ') || undefined}
        onChange={event => onChange(event.target.value)} onBlur={onBlur} />
      <button type="button" className="icon-button" aria-label={shown ? 'Hide key' : 'Show key'} title={shown ? 'Hide key' : 'Show key'} onClick={() => setShown(!shown)}>{shown ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}</button>
      {error && <span id={`${id}-error`} className="key-error" role="alert">{error}</span>}
    </span>}</Field>
  </div>
}
