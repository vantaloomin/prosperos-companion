import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, UserPlus } from 'lucide-react'
import { api } from '../../api'
import type { View } from '../../companion'
import type { CharacterDefinition, Companion } from '../../types'
import { CharacterForm, StartNotice, type Start } from './Character'
import { splitStart } from './helper'
import { QuickStart } from './QuickStart'
import { ImportCharacter } from './ImportCharacter'
import { refocus } from './refocus'
import { givenName } from './castText'
import { started } from './started'
import { useCast } from '../groups/groupState'
import { mainOf, ownChatText } from './mainText'
import { SectionFold } from './SectionFold'

/** Worlds' way to someone new: made from scratch, with the same quick start and form as the first. */
export function AnotherSection({ name, go }: { name: string; go: (view: View) => void }) {
  return (
    <SectionFold title="Someone new" className="form-stack" about={`Make another companion from scratch, written your way, to live in this world alongside ${name}. They get a chat of their own, and everyone already here keeps theirs.`}>
      <div className="form-actions">
        <button type="button" className="button" onClick={() => go('another')}><UserPlus aria-hidden="true" />Create another companion</button>
      </div>
    </SectionFold>
  )
}

/** Another companion beside the ones here (companion/cast.py `add`): they live in the same town, start in the open
 * companion's city and time zone unless the user picks otherwise, and their chat opens once created. */
export function AnotherCompanion({ companion, go }: { companion: Companion; go: (view: View) => void }) {
  const client = useQueryClient()
  const [start, setStart] = useState<Start | null>(null)
  const old = companion.version.name
  const main = mainOf(useCast().data?.members ?? [])?.name ?? old
  const { home_city: city = '', location = '', timezone } = companion.version.definition
  const begin = (definition: CharacterDefinition, how: Omit<Start, 'definition' | 'attempt'>) =>
    setStart((current) => ({ definition, ...how, attempt: (current?.attempt ?? 0) + 1 }))
  const heading = (<>
    <button type="button" className="text-button inline back-link" onClick={() => go('worlds')}><ChevronLeft aria-hidden="true" />Back to Worlds</button>
    <header className="page-header">
      <div>
        <h1>Create another companion</h1>
        <p className="subtle">They live in this world alongside {old}. Nothing here is required, and you can change everything later.</p>
      </div>
    </header>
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
    // Written with the name of someone already met, they are that person: their chat says so, with Undo.
    if (saved.townsfolk_key) started({ id: saved.id, name: givenName(saved.version.name), joined: true })
    await refocus(client)
    return saved
  }
  return (
    <CharacterForm key={`another-${start.attempt}`} companion={null} start={start} onRestart={() => setStart(null)} go={go} saved={null} onSaved={() => undefined}
      create={{
        save, label: 'Create companion', heading, under: ownChatText(null, main),
        notice: <StartNotice start={start} onRestart={() => setStart(null)} />,
      }} />
  )
}
