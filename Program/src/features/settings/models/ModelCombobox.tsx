// Searchable model list adapted from prosperos-study src/features/models/ModelCombobox.tsx at bbcbde4. The list and
// the typed ID are one box: a name filters what the service listed, and an ID it did not list can be used as typed.
import { ChevronDown, Check } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { Field } from '../../../components/Fields'
import { pickerOptions, type DiscoveredModel } from './discovery'

interface Props {
  label: string
  tip?: string
  /** What the service listed; empty until the connection is tested. */
  models: DiscoveredModel[]
  value: string
  onChange: (id: string) => void
  placeholder: string
  /** The model the app would pick, first in the list and marked. */
  recommended?: string
}

export function ModelCombobox({ label, tip, models, value, onChange, placeholder, recommended }: Props) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState<string | null>(null)
  const [active, setActive] = useState(0)
  const list = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const typed = query?.trim() ?? ''
  const options = useMemo(() => pickerOptions(models, typed, recommended), [models, typed, recommended])
  const shown = models.find(model => model.id === value)?.name ?? value
  const close = () => { setOpen(false); setQuery(null) }
  const choose = (model: string) => { onChange(model); close(); input.current?.focus() }
  // Leaving the box keeps an ID the service did not list; half a name that still matches something is only a search.
  const leave = () => { if (query !== null && (!typed || !models.length || (options.length === 1 && options[0].typed))) onChange(typed); close() }
  const listed = open && options.length > 0
  useEffect(() => { if (listed) scrollActiveOption(list.current, active) }, [active, listed, options])
  const keyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape' && listed) { event.preventDefault(); event.stopPropagation(); close(); return }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault(); setOpen(true)
      setActive(index => Math.max(0, Math.min(options.length - 1, open ? index + (event.key === 'ArrowDown' ? 1 : -1) : 0)))
    }
    if (event.key === 'Enter' && listed) { event.preventDefault(); if (options[active]) choose(options[active].id) }
  }
  return <div className="model-combobox" onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) leave() }}>
    <Field label={label} tip={tip}>{(fieldId, describedBy) => <div className="model-search-input">
      <input ref={input} id={fieldId} role="combobox" autoComplete="off" maxLength={200} aria-describedby={describedBy} aria-expanded={listed} aria-controls={`${id}-list`} aria-autocomplete="list" aria-activedescendant={listed && options[active] ? `${id}-${active}` : undefined}
        value={query ?? shown} placeholder={placeholder} onClick={() => setOpen(true)} onFocus={(event) => { event.currentTarget.select(); setOpen(true); setActive(0) }}
        onChange={event => { setQuery(event.target.value); setOpen(true); setActive(0) }} onKeyDown={keyDown} />
      {models.length > 0 && <button type="button" className="icon-button" tabIndex={-1} aria-label="Show models" onMouseDown={event => event.preventDefault()} onClick={() => { input.current?.focus(); setOpen(!open) }}><ChevronDown size={16} /></button>}
    </div>}</Field>
    {listed && <div className="model-search-popup"><div ref={list} id={`${id}-list`} role="listbox" aria-label={label}>
      {options.map((option, index) => <div key={option.id} id={`${id}-${index}`} role="option" aria-selected={option.id === value} data-active={index === active} onMouseDown={event => event.preventDefault()} onMouseMove={() => setActive(index)} onClick={() => choose(option.id)}>
        <span>{option.typed ? `Use “${option.id}”` : option.name}{!option.typed && option.name !== option.id && <small>{option.id}</small>}</span>
        {option.id === recommended && <span className="row-value">Recommended</span>}{option.id === value && <Check size={15} aria-hidden="true" />}
      </div>)}
    </div></div>}
  </div>
}

function scrollActiveOption(list: HTMLDivElement | null, index: number) {
  const option = list?.children[index]
  if (!list || !option) return
  const box = list.getBoundingClientRect()
  const item = option.getBoundingClientRect()
  if (item.top < box.top) list.scrollTop -= box.top - item.top
  if (item.bottom > box.bottom) list.scrollTop += item.bottom - box.bottom
}
