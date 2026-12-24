import { useEffect, useRef, type ReactNode } from 'react'
import { Heart } from 'lucide-react'
import type { Dating as DatingData, DatingCard } from '../../types'
import { cardHeading } from './datingText'
import { Photo } from './Photo'

interface MatchProps { data: DatingData; card: DatingCard; onKeepLooking: () => void; children: ReactNode }

/** A match has the deck's place to itself until the user talks to them or keeps looking; then it is under Your matches. */
export function Match({ data, card, onKeepLooking, children }: MatchProps) {
  const heading = useRef<HTMLHeadingElement>(null)
  // The card's buttons went with it, so focus comes here and a screen reader reads who it is.
  useEffect(() => { heading.current?.focus() }, [])
  return (
    <section className="dating-card dating-match" aria-labelledby="dating-match-heading">
      <div className="dating-logo" aria-hidden="true"><Heart /></div>
      <h2 ref={heading} id="dating-match-heading" tabIndex={-1}>{data.words.matched}</h2>
      {data.photos && <Photo personKey={card.key} name={card.name} />}
      <p>{cardHeading(card)}{card.job && ` · ${card.job}`}</p>
      <p className="subtle">{card.bio}</p>
      <div className="dating-match-actions">{children}<button type="button" className="text-button" onClick={onKeepLooking}>Keep looking</button></div>
    </section>
  )
}
