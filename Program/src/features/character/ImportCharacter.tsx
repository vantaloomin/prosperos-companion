import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileUp } from 'lucide-react'
import { api } from '../../api'
import type { Connection } from '../../types'
import { BringCharacter } from './BringCharacter'
import { PasteCharacter } from './PasteCharacter'
import { StudyImport } from './StudyImport'
import type { SplitResult } from './helper'

type Way = 'file' | 'text' | 'study'
const WAYS: { id: Way; label: string }[] = [{ id: 'file', label: 'File' }, { id: 'text', label: 'Text' }, { id: 'study', label: 'Prospero’s Study' }]

/** One Import button under the quick start, for a character the user already has: a file from another app, their own
 * notes pasted in, or one from Prospero's Study (`first`: only while the world has no companion yet). */
export function ImportCharacter({ onSplit, first = false }: { onSplit: (result: SplitResult) => void; first?: boolean }) {
  const connection = useQuery({ queryKey: ['connection'], queryFn: () => api<{ connection: Connection | null }>('/connection').then((data) => data.connection) })
  const [open, setOpen] = useState(false)
  const [way, setWay] = useState<Way>('file')
  return (
    <section className="quick-start import-character" aria-labelledby="import-title">
      <div className="import-character-head">
        <h2 id="import-title">Already have a character?</h2>
        <button type="button" className="button" aria-expanded={open} onClick={() => setOpen(!open)}><FileUp aria-hidden="true" />Import</button>
      </div>
      {open && <div className="form-stack">
        <div className="segmented" role="radiogroup" aria-label="Import from">
          {WAYS.filter((item) => first || item.id !== 'study').map((item) => (
            <label key={item.id}><input type="radio" className="visually-hidden" name="import-way" checked={way === item.id} onChange={() => setWay(item.id)} /><span>{item.label}</span></label>
          ))}
        </div>
        {way === 'file' && <BringCharacter bare />}
        {way === 'text' && <PasteCharacter connected={!!connection.data} onSplit={onSplit} />}
        {way === 'study' && <StudyImport />}
      </div>}
    </section>
  )
}
