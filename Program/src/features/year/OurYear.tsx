import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type RefObject } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ChevronLeft, ChevronRight } from 'lucide-react'
import { api } from '../../api'
import type { View } from '../../companion'
import type { Companion, Scrapbook, ScrapbookItem, ScrapbookListing, ScrapbookPage, ScrapbookPeriod } from '../../types'
import { Loading, Notice } from '../../components/Feedback'
import { ErrorNotice } from '../../components/ErrorNotice'
import { imageFile } from '../feed/imageState'
import { ALL_OF_IT, SCRAPBOOKS_KEY, rememberMode, rememberedMode, type ScrapbookMode, dayText, firstKey, pageAt, spanText, sparse } from './yearText'
import { guestsLine } from '../character/weddingText'
import { AllOfIt } from './AllOfIt'
import { reducedMotion } from '../../motion'

/**
 * Our year so far: a scrapbook of your time with them, one page at a time. Swipe on a phone; arrows, the dots or
 * the arrow keys on a computer. Every page comes from what happened, written by templates.
 */
export function OurYear({ companion, go }: { companion: Companion; go: (view: View) => void }) {
  const name = companion.version.name
  const listing = useQuery({ queryKey: SCRAPBOOKS_KEY, queryFn: () => api<ScrapbookListing>('/life/year') })
  const [chosen, setChosen] = useState<string | null>(null)
  const [mode, setMode] = useState<ScrapbookMode>(rememberedMode)
  const key = chosen ?? firstKey(listing.data)
  const all = showsAll(mode, listing.data)
  useSeen(listing.data, setChosen)
  const book = useQuery({ queryKey: ['scrapbook', key], queryFn: () => api<Scrapbook>(`/life/year/${key}`), enabled: key !== null && !all })
  const choose = (next: ScrapbookMode) => { setMode(next); rememberMode(next) }
  return (
    <section className={`page our-year${all ? ' our-year-all' : ''}`}>
      <button type="button" className="text-button" onClick={() => go('memories')}><ArrowLeft aria-hidden="true" />Memories</button>
      {key && <ModeChoice mode={all ? ALL_OF_IT : 'years'} onChoose={choose} />}
      <YearHeader book={book.data} all={all} name={name} periods={listing.data?.periods ?? []} chosen={key} onChoose={setChosen} />
      <Waiting listing={listing} name={name} empty={!key} />
      {all ? <AllOfIt name={name} /> : <Book book={book} />}
    </section>
  )
}

function Waiting({ listing, name, empty }: { listing: { isPending: boolean; error: Error | null; isSuccess: boolean }; name: string; empty: boolean }) {
  if (listing.isPending) return <Loading label="Loading your scrapbook" />
  if (listing.error) return <ErrorNotice error={listing.error} />
  if (listing.isSuccess && empty) return <Notice>Your scrapbook starts with your first message to {name}. Come back once you have talked for a while.</Notice>
  return null
}

/** All of it, unless Today pointed here to open a year's scrapbook. */
function showsAll(mode: ScrapbookMode, listing: ScrapbookListing | undefined): boolean {
  return mode === ALL_OF_IT && !listing?.featured
}

/** Year by year (the swipeable scrapbooks) or All of it (the whole time as a timeline you can correct). */
function ModeChoice({ mode, onChoose }: { mode: ScrapbookMode; onChoose: (mode: ScrapbookMode) => void }) {
  const name = useId()
  return (
    <div className="segmented year-mode" role="radiogroup" aria-label="Show">
      {([['years', 'Year by year'], [ALL_OF_IT, 'All of it']] as const).map(([value, label]) => (
        <label key={value}>
          <input type="radio" className="visually-hidden" name={name} value={value} checked={mode === value} onChange={() => onChoose(value)} />
          <span>{label}</span>
        </label>
      ))}
    </div>
  )
}

function Book({ book }: { book: { data?: Scrapbook; error: Error | null } }) {
  if (book.error) return <ErrorNotice error={book.error} />
  return book.data ? <Pages key={book.data.key} book={book.data} /> : null
}

/** Opening the scrapbook Today pointed to keeps Today's card away; the page stays on that scrapbook. */
function useSeen(listing: ScrapbookListing | undefined, setChosen: (key: string) => void) {
  const client = useQueryClient()
  const featured = listing?.featured ?? null
  useEffect(() => {
    if (!featured) return
    setChosen(featured)
    void api<ScrapbookListing>(`/life/year/${featured}/seen`, {}).then((listing) => client.setQueryData(SCRAPBOOKS_KEY, listing)).catch(() => undefined)
  }, [featured, setChosen, client])
}

function YearHeader({ book, all, name, periods, chosen, onChoose }: { book?: Scrapbook; all: boolean; name: string; periods: ScrapbookPeriod[]; chosen: string | null; onChoose: (key: string) => void }) {
  return (
    <header className="year-header">
      <h1>{all ? 'Our time together' : book?.title ?? 'Our year so far'}</h1>
      <p className="subtle">{all ? `Your whole time with ${name}, a line a week lately and a month or a year further back. ${name.split(' ')[0]} remembers it this way, so correct anything that is not how you remember it.`
        : book ? spanText(book.start, book.end) : `A look back at your time with ${name}, from what really happened.`}</p>
      {!all && periods.length > 1 && (
        <select aria-label="Which year" value={chosen ?? ''} onChange={(event) => onChoose(event.target.value)}>
          {periods.map((period) => <option key={period.key} value={period.key}>{period.title}</option>)}
        </select>
      )}
    </header>
  )
}

const JOKES_SHOWN = 6

/** The height of the page showing, so a long page does not stretch the short ones beside it. */
function usePageHeight(strip: RefObject<HTMLDivElement | null>, current: number): number | undefined {
  const [height, setHeight] = useState<number>()
  useLayoutEffect(() => {
    const page = strip.current?.children[current]
    if (!page) return
    const measure = () => setHeight(page.getBoundingClientRect().height)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(page)
    return () => observer.disconnect()
  }, [strip, current])
  return height
}

function Pages({ book }: { book: Scrapbook }) {
  const top = useRef<HTMLElement>(null)
  const strip = useRef<HTMLDivElement>(null)
  // The page a button, dot or key is scrolling to; the pages passed on the way do not count as showing.
  const target = useRef<number | null>(null)
  const [current, setCurrent] = useState(0)
  const height = usePageHeight(strip, current)
  const count = book.pages.length
  useEffect(() => { strip.current?.scrollTo({ left: 0 }) }, [book.key])
  const turn = (next: number) => {
    if (next === current) return
    setCurrent(next)
    // From far down a long page, the next one starts at its top.
    top.current?.scrollIntoView({ block: 'nearest', behavior: 'auto' })
  }
  const scrolled = (node: HTMLDivElement) => {
    if (target.current === null) return turn(pageAt(node.scrollLeft, node.clientWidth, count))
    if (Math.abs(node.scrollLeft - target.current * node.clientWidth) < 2) target.current = null
  }
  const byHand = () => { target.current = null }
  const show = (index: number) => {
    const node = strip.current
    if (!node) return
    const next = Math.min(count - 1, Math.max(0, index))
    if (next === current) return
    target.current = next
    turn(next)
    node.scrollTo({ left: next * node.clientWidth, behavior: reducedMotion() ? 'auto' : 'smooth' })
  }
  const keys = (event: KeyboardEvent) => {
    if (event.key === 'ArrowRight') { event.preventDefault(); show(current + 1) }
    if (event.key === 'ArrowLeft') { event.preventDefault(); show(current - 1) }
  }
  return (
    <div className="year-book">
      <nav ref={top} className="year-controls" aria-label="Pages">
        <button type="button" className="icon-button" aria-label="Previous page" disabled={current === 0} onClick={() => show(current - 1)}><ChevronLeft aria-hidden="true" /></button>
        <ol className="year-dots">
          {book.pages.map((page, index) => (
            <li key={`${page.kind}-${index}`}><button type="button" aria-label={`Page ${index + 1}: ${page.title}`} aria-current={index === current ? 'step' : undefined} onClick={() => show(index)} /></li>
          ))}
        </ol>
        <button type="button" className="icon-button" aria-label="Next page" disabled={current >= count - 1} onClick={() => show(current + 1)}><ChevronRight aria-hidden="true" /></button>
      </nav>
      <div ref={strip} className="year-pages" tabIndex={0} role="group" aria-roledescription="scrapbook" aria-label={`${book.title}, page ${current + 1} of ${count}`}
        style={{ height }} onKeyDown={keys} onPointerDown={byHand} onWheel={byHand} onScroll={(event) => scrolled(event.currentTarget)}>
        {book.pages.map((page, index) => (
          <article key={`${page.kind}-${index}`} className={`year-page year-page-${page.kind}${sparse(page) ? ' year-page-sparse' : ''}`} aria-label={`Page ${index + 1}: ${page.title}`} aria-hidden={index !== current}>
            <PageBody page={page} name={book.name} showing={index === current} />
          </article>
        ))}
      </div>
    </div>
  )
}

function PageBody({ page, name, showing }: { page: ScrapbookPage; name: string; showing: boolean }) {
  if (page.kind === 'cover') return <>
    <p className="eyebrow">{page.subtitle}</p>
    <h2>{page.title}</h2>
    <dl className="year-stats">
      {page.stats.map((stat) => <div key={stat.label}><dt>{stat.label}</dt><dd>{stat.value}</dd></div>)}
    </dl>
  </>
  if (page.kind === 'first') return <>
    <p className="eyebrow">{dayText(page.date, true)}</p>
    <h2>{page.title}</h2>
    <figure className="year-quote"><blockquote>{page.said}</blockquote><figcaption>You</figcaption></figure>
    {page.reply && <figure className="year-quote reply"><blockquote>{page.reply}</blockquote><figcaption>{name}</figcaption></figure>}
  </>
  if (page.kind === 'photos') return <>
    <h2>{page.title}</h2>
    <ul className="year-photos">
      {page.photos.map((photo) => <li key={photo.ref}><img src={imageFile(photo.ref)} alt={photo.summary} loading="lazy" />{photo.date && <span>{dayText(photo.date)}</span>}</li>)}
    </ul>
  </>
  if (page.kind === 'wedding') return <WeddingPage page={page} />
  if (page.kind === 'closing') return <>
    <h2>{page.title}</h2>
    <p className="year-closing">{page.text}</p>
  </>
  if (page.kind === 'jokes') return <>
    <h2>{page.title}</h2>
    <Jokes items={page.items} showing={showing} />
    {page.note && <p className="subtle">{page.note}</p>}
  </>
  return <>
    <h2>{page.title}</h2>
    <Items items={page.items} />
  </>
}

/** Running jokes: the first six at two lines each, and a button for the rest and the full words (Iris, v1.7.5). */
function Jokes({ items, showing }: { items: ScrapbookItem[]; showing: boolean }) {
  const list = useRef<HTMLUListElement>(null)
  const [open, setOpen] = useState(false)
  const [cut, setCut] = useState(false)
  useEffect(() => {
    const node = list.current
    if (open || !node) return
    const observer = new ResizeObserver(() => setCut([...node.querySelectorAll('span')].some((text) => text.scrollHeight > text.clientHeight + 1)))
    observer.observe(node)
    return () => observer.disconnect()
  }, [open])
  const more = items.length > JOKES_SHOWN
  return <>
    <ul ref={list} className={`year-items${open ? '' : ' year-items-short'}`}>
      {(open ? items : items.slice(0, JOKES_SHOWN)).map((item, index) => <li key={index}><span>{item.text}</span></li>)}
    </ul>
    {(open || more || cut) && <button type="button" className="text-button year-more" aria-expanded={open} tabIndex={showing ? undefined : -1} onClick={() => setOpen(!open)}>
      {open ? 'Show less' : more ? `Show all ${items.length}` : 'Show in full'}
    </button>}
  </>
}

/** Your wedding (companion/life/wedding.py): the photo, where, the order of the day and who came. */
function WeddingPage({ page }: { page: Extract<ScrapbookPage, { kind: 'wedding' }> }) {
  return <>
    <p className="eyebrow">{dayText(page.date, true)}</p>
    <h2>{page.title}</h2>
    {page.photo && <figure className="year-wedding-photo"><img src={imageFile(page.photo)} alt={page.photo_alt} loading="lazy" /></figure>}
    <p className="year-closing">{page.text}</p>
    <h3 className="year-day-label">The day</h3>
    <ul className="year-day">{page.items.map((item) => <li key={item.text}>{item.text}</li>)}</ul>
    {page.guests.length > 0 && <p className="subtle">{guestsLine(page.guests, page.more ?? 0)}</p>}
  </>
}

function Items({ items }: { items: ScrapbookItem[] }) {
  return (
    <ul className="year-items">
      {items.map((item, index) => <li key={`${item.date ?? ''}-${index}`}>{item.date && <time dateTime={item.date}>{item.until && item.until !== item.date ? `${dayText(item.date)} to ${dayText(item.until)}` : dayText(item.date)}</time>}<span>{item.text}</span></li>)}
    </ul>
  )
}
