import type { ReactNode } from 'react'
import { useState } from 'react'
import { FoldRow } from '../../components/Rows'

interface Props {
  title: string
  /** What the section is for, first thing inside once it opens. */
  about?: ReactNode
  className?: string
  /** Open from the start, for a section that comes back with news to show. */
  startOpen?: boolean
  children: ReactNode
}

/** One section of the Character page (and who lives here, in Worlds) as a row that opens to its detail. */
export function SectionFold({ title, about, className, startOpen = false, children }: Props) {
  const [open, setOpen] = useState(startOpen)
  return (
    <FoldRow summary={title} open={open} onToggle={setOpen}>
      <div className={className ? `fold-extra section-fold ${className}` : 'fold-extra section-fold'}>
        {about && <p className="subtle">{about}</p>}
        {children}
      </div>
    </FoldRow>
  )
}
