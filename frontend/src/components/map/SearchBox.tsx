import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import type { Branch, Zone } from '../../api'
import { CloseIcon, PinIcon, SearchIcon, StoreIcon } from '../icons'
import { SEARCH_GROUPS, searchMap, type SearchResult } from './search'

type Props = {
  zones: Zone[]
  unprofitable: Zone[]
  branches: Branch[]
  districts: string[]
  onPick: (result: SearchResult) => void
}

const ICON: Record<SearchResult['kind'], typeof PinIcon> = {
  district: PinIcon,
  zone: SearchIcon,
  branch: StoreIcon,
}

/** Search over what is on the map (districts, zones and agencies). The "/" key focuses it. */
export function SearchBox({ zones, unprofitable, branches, districts, onPick }: Props) {
  const id = useId()
  const input = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false) // the list of results
  const [active, setActive] = useState(0)

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName
      if (e.key !== '/' || tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
      e.preventDefault()
      input.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const results = useMemo(
    () => searchMap(query, { zones, unprofitable, branches, districts }),
    [query, zones, unprofitable, branches, districts],
  )
  const showList = open && query.trim() !== ''
  const current = results[Math.min(active, results.length - 1)]

  const pick = (result: SearchResult) => {
    onPick(result)
    setQuery('')
    setOpen(false)
    input.current?.blur()
  }

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Escape') {
      e.stopPropagation() // do not also close the zone card behind
      if (query) setQuery('')
      else input.current?.blur()
      setOpen(false)
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (results.length === 0) return
      e.preventDefault()
      setOpen(true)
      const step = e.key === 'ArrowDown' ? 1 : -1
      setActive((i) => (Math.min(i, results.length - 1) + step + results.length) % results.length)
    } else if (e.key === 'Enter' && showList && current) {
      e.preventDefault()
      pick(current)
    }
  }

  return (
    <div
      className="search-box"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false)
      }}
    >
      <span className="field-ico">
        <SearchIcon size={17} />
      </span>
      <input
        ref={input}
        className="search-input"
        type="search"
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-activedescendant={showList && current ? `${id}-${current.key}` : undefined}
        aria-label="Buscar zona, distrito o agencia"
        placeholder="Buscar zona, distrito, agencia…"
        autoComplete="off"
        value={query}
        onChange={(e) => {
          setQuery(e.target.value)
          setActive(0)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
      />
      {query && (
        <button
          className="search-clear"
          aria-label="Borrar búsqueda"
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            setQuery('')
            input.current?.focus()
          }}
        >
          <CloseIcon size={14} />
        </button>
      )}
      {showList && (
        <div className="card search-results" id={`${id}-list`} role="listbox">
          {results.length === 0 && <p className="small search-empty">Sin resultados para «{query.trim()}».</p>}
          {SEARCH_GROUPS.map(({ kind, title }) => {
            const group = results.filter((r) => r.kind === kind)
            if (group.length === 0) return null
            const Icon = ICON[kind]
            return (
              <div key={kind} role="group" aria-label={title}>
                <span className="sec search-group">{title}</span>
                {group.map((r) => (
                  <div
                    key={r.key}
                    id={`${id}-${r.key}`}
                    role="option"
                    aria-selected={r === current}
                    className={`search-opt ${r === current ? 'active' : ''}`}
                    onMouseDown={(e) => e.preventDefault()} // keep the focus in the input
                    onMouseEnter={() => setActive(results.indexOf(r))}
                    onClick={() => pick(r)}
                  >
                    <span className="opt-ico">
                      <Icon size={15} />
                    </span>
                    <span className="grow">
                      <span className="zn">{r.label}</span>
                      <span className="zd">{r.detail}</span>
                    </span>
                  </div>
                ))}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
