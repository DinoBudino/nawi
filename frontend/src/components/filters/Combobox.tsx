import { useMemo, useState, type KeyboardEvent, type ReactNode } from 'react'
import { normalize } from '../../text'
import { CheckIcon, SearchIcon } from '../icons'
import { Popover } from './Popover'

export type ComboOption = { value: string; label: string; hint?: string }

type Props = {
  icon?: ReactNode
  /** What the control is, for the tooltip and the search box. */
  label: string
  value: string
  options: ComboOption[]
  onChange: (value: string) => void
  /** Show a search box (for long lists, like Select2). */
  searchable?: boolean
  /** Small title shown at the top of the open list. */
  heading?: string
  width?: number
  portal?: boolean
}

/** A dropdown that looks like the other bar menus and, for long lists, filters as you type. */
export function Combobox({ icon, label, value, options, onChange, searchable = false, heading, width = 280, portal = false }: Props) {
  const current = options.find((o) => o.value === value)
  return (
    <Popover
      className="combo"
      icon={icon}
      label={current?.label ?? label}
      title={`${label}: ${current?.label ?? ''}`}
      width={width}
      portal={portal}
    >
      {(close) => (
        <ComboList
          label={label}
          value={value}
          options={options}
          searchable={searchable}
          heading={heading}
          onPick={(v) => {
            onChange(v)
            close()
          }}
        />
      )}
    </Popover>
  )
}

function ComboList({
  label,
  value,
  options,
  searchable,
  heading,
  onPick,
}: {
  label: string
  value: string
  options: ComboOption[]
  searchable: boolean
  heading?: string
  onPick: (value: string) => void
}) {
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(() => Math.max(0, options.findIndex((o) => o.value === value)))
  const shown = useMemo(() => {
    const needle = normalize(query.trim())
    return needle ? options.filter((o) => normalize(o.label).includes(needle)) : options
  }, [options, query])
  const index = Math.min(active, shown.length - 1)

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (shown.length === 0) return
      setActive((index + (e.key === 'ArrowDown' ? 1 : -1) + shown.length) % shown.length)
    } else if (e.key === 'Enter' && shown[index]) {
      e.preventDefault()
      onPick(shown[index].value)
    }
  }

  return (
    <div className="combo-panel" onKeyDown={onKeyDown}>
      {heading && <span className="sec combo-heading">{heading}</span>}
      {searchable && (
        <div className="combo-search">
          <SearchIcon size={15} />
          <input
            autoFocus
            type="search"
            placeholder={`Buscar ${label.toLowerCase()}…`}
            aria-label={`Buscar ${label.toLowerCase()}`}
            autoComplete="off"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setActive(0)
            }}
          />
        </div>
      )}
      <div className="combo-list" role="listbox" aria-label={label}>
        {shown.length === 0 && <p className="small combo-empty">Sin resultados para «{query.trim()}».</p>}
        {shown.map((o, i) => (
          <button
            type="button"
            key={o.value}
            role="option"
            aria-selected={o.value === value}
            className={`combo-opt ${o.value === value ? 'on' : ''} ${i === index ? 'active' : ''}`}
            onMouseEnter={() => setActive(i)}
            onClick={() => onPick(o.value)}
            ref={(el) => {
              if (!el || i !== index) return
              const list = el.parentElement
              if (!list) return
              const top = el.getBoundingClientRect().top - list.getBoundingClientRect().top + list.scrollTop
              if (top < list.scrollTop) list.scrollTop = top
              else if (top + el.offsetHeight > list.scrollTop + list.clientHeight) {
                list.scrollTop = top + el.offsetHeight - list.clientHeight
              }
            }}
          >
            <span className="grow">{o.label}</span>
            {o.hint && <span className="small">{o.hint}</span>}
            {o.value === value && <CheckIcon size={15} />}
          </button>
        ))}
      </div>
    </div>
  )
}
