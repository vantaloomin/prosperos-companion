import { useState, type FormEvent } from 'react'
import { api } from '../../api'
import type { Relationship } from '../../types'
import { Notice } from '../../components/Feedback'
import { Field, TextArea } from '../../components/Fields'
import { RELATIONSHIPS, guessTimezone } from './definition'
import { CardButton } from './CardButton'
import type { SplitResult } from './helper'
import { Writing } from './Writing'
import { useCancellable } from './useCancellable'

interface Props { connected: boolean; onSplit: (result: SplitResult) => void }

/** A character the user already has, pasted or opened from a card, split into the form's fields by their text model. */
export function PasteCharacter({ connected, onSplit }: Props) {
  const [text, setText] = useState('')
  const [relationship, setRelationship] = useState<Relationship>('friendship')
  const { busy, run, cancel } = useCancellable()
  const [error, setError] = useState('')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setError('')
    void run(async (signal) => onSplit(await api<SplitResult>('/companion/draft/split', { text, relationship, timezone: guessTimezone() }, 'POST', signal)),
      (failure) => setError(failure instanceof Error ? failure.message : 'The character could not be split into fields.'))
  }

  return (
      <form className="form-stack" onSubmit={submit}>
        <TextArea label="Your character" value={text} onChange={setText} maxLength={40000} rows={6} fits
          placeholder={'Name: Dana Whitfield\nDana is 34 and works nights as a nurse…'} hint="Notes, a bio, a character card or a scene, in any order. You review everything before it is saved." />
        <CardButton onText={setText} onError={setError} disabled={busy} />
        <Field label="Relationship" tip="Someone you haven't met yet starts as a Friendship at Just met. Romance starts only with your yes.">
          {(id, hint) => (
            <select id={id} aria-describedby={hint} value={relationship} onChange={(event) => setRelationship(event.target.value as Relationship)}>
              {RELATIONSHIPS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
            </select>
          )}
        </Field>
        {!connected && <Notice>Sorting pasted text into the fields needs a text model, and none is connected yet.</Notice>}
        {busy && <Writing label="Sorting your character into the fields." onCancel={cancel} />}
        {error && <Notice tone="error">{error}</Notice>}
        <div className="form-actions">
          <button type="submit" className="button primary" disabled={!connected || busy || !text.trim()}>{busy ? 'Splitting…' : 'Split into fields'}</button>
        </div>
      </form>
  )
}
