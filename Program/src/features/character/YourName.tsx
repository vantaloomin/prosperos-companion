import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import { TextInput } from '../../components/Fields'
import type { Persona, Worlds } from '../../types'
import { WORLDS_KEY, useWorlds } from '../worlds/useWorlds'

/** The user's name, asked once on the first run and used everywhere: what companions call them, and what Matchlight
 * starts from. It saves on its own, and can stay empty. */
export function YourName() {
  const persona = useWorlds().data?.persona
  return persona ? <NameField key={persona.id} persona={persona} /> : null
}

function NameField({ persona }: { persona: Persona }) {
  const client = useQueryClient()
  const [name, setName] = useState(persona.name)
  const [error, setError] = useState('')
  const save = async () => {
    const next = name.trim()
    if (next === persona.name) return
    try {
      client.setQueryData(WORLDS_KEY, await api<Worlds>(`/worlds/personas/${persona.id}`, { name: next }, 'PATCH'))
      void client.invalidateQueries({ queryKey: ['dating'] })
      setError('')
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'That was not saved.') }
  }
  // Leaving the box saves; so does Enter, and a button pressed straight from it.
  return <form className="welcome-name" onSubmit={(event) => { event.preventDefault(); void save() }} onBlur={() => void save()}>
    <TextInput label="Your name" value={name} maxLength={80} onChange={setName} />
    {error && <p className="error-text" role="alert">{error}</p>}
  </form>
}
