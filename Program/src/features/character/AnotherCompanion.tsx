import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, UserPlus } from 'lucide-react'
import { api } from '../../api'
import type { View } from '../../companion'
import type { CharacterDefinition, Companion } from '../../types'
import { Notice } from '../../components/Feedback'
import { CharacterForm, StartNotice, type Start } from './Character'
import { splitStart } from './helper'
import { QuickStart } from './QuickStart'
import { ImportCharacter } from './ImportCharacter'
import { refocus } from './refocus'

/** The Character page's way to someone new: made from scratch, with the same quick start and form as the first. */
export function AnotherSection({ name, go }: { name: string; go: (view: View) => void }) {
  return (
    <section className="settings-section form-stack" aria-labelledby="another-heading">
      <div>
        <h2 id="another-heading">Someone new</h2>
        <p className="subtle">Make another companion from scratch, written your way, to live in this world alongside {name}. They become your main character, and {name} steps back, keeping every chat and memory and goes on with their own life, and you can switch between them any time.</p>
      </div>
      <div className="form-actions">
        <button type="button" className="button" onClick={() => go('another')}><UserPlus aria-hidden="true" />Create another companion</button>
      </div>
    </section>
  )
}

/** Another companion beside the main character (companion/cast.py `add`): they live in the same town, start in
 * the main character's city and time zone unless the user picks otherwise, and take over once created. */
export function AnotherCompanion({ companion, go }: { companion: Companion; go: (view: View) => void }) {
  const client = useQueryClient()
  const [start, setStart] = useState<Start | null>(null)
  const old = companion.version.name
  const { home_city: city = '', location = '', timezone } = companion.version.definition
  const begin = (definition: CharacterDefinition, how: Omit<Start, 'definition' | 'attempt'>) =>
    setStart((current) => ({ definition, ...how, attempt: (current?.attempt ?? 0) + 1 }))
  const heading = (<>
    <button type="button" className="text-button inline back-link" onClick={() => go('character')}><ChevronLeft aria-hidden="true" />Back to {old}</button>
    <header className="page-header">
      <div>
        <h1>Create another companion</h1>
        <p className="subtle">They live in this world alongside {old}. Nothing here is required, and you can change everything later.</p>
      </div>
    </header>
    <div className="start-notice"><Notice>Once you create them, they become your main character. {old} steps back: everything you two shared stays, {old} goes on living around town, and you can switch back from the Character page or the Chats button.</Notice></div>
  </>)
  if (!start) {
    return (
      <section className="page create-page">
        {heading}
        <QuickStart another={{ name: old, city, timezone }} onDraft={(definition, dealt) => begin(definition, { drafted: true, dealt })}
          onManual={(definition) => begin({ ...definition, location: definition.home_city === city && location ? location : definition.location }, { drafted: false, byHand: true })} go={go} />
        <ImportCharacter onSplit={(result) => begin(result.definition, splitStart(result))} />
      </section>
    )
  }
  const save = async (definition: CharacterDefinition) => {
    const saved = await api<Companion>('/companion/another', definition)
    await refocus(client)
    return saved
  }
  return (
    <CharacterForm key={`another-${start.attempt}`} companion={null} start={start} onRestart={() => setStart(null)} go={go} saved={null} onSaved={() => undefined}
      create={{
        save, label: 'Create companion', heading,
        notice: <StartNotice start={start} onRestart={() => setStart(null)} />,
      }} />
  )
}
