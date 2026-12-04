import { useState, type ReactNode } from 'react'
import { normalize } from '../../text'
import { CheckIcon } from '../icons'
import { Popover } from './Popover'

export type MultiOption = { value: string; label: string; hint?: string; group?: string }

type Props = {
  label: string
  values: string[]
  options: MultiOption[]
  onChange: (values: string[]) => void
  icon?: ReactNode
  width?: number
}

/** A dropdown with checkboxes: several options at once; the button says how many are picked. */
export function MultiSelect({ label, values, options, onChange, icon = null, width = 260 }: Props) {
  const [search, setSearch] = useState('')
  const visible = options.filter((o) => normalize(o.label).includes(normalize(search)))
  const picked = new Set(values)
  const total = new Set(options.map((o) => o.value)).size
  const summary =
    values.length === 0
      ? 'Todos'
      : values.length === 1
        ? (options.find((o) => o.value === values[0])?.label ?? '1 seleccionado')
        : `${values.length} seleccionados`
  const toggle = (v: string) => onChange(picked.has(v) ? values.filter((x) => x !== v) : [...values, v])

  return (
    <Popover className="combo multi" icon={icon} label={summary} title={`${label}: ${summary}`} width={width}>
      <div className="combo-panel">
        <input className="search" aria-label={`Buscar ${label}`} placeholder={`Buscar ${label.toLowerCase()}…`} value={search} onChange={(e) => setSearch(e.target.value)} />
        <div className="between multi-head">
          <span className="small">
            {values.length} de {total} seleccionados
          </span>
          {values.length > 0 && (
            <button className="text-btn" onClick={() => onChange([])}>
              Limpiar
            </button>
          )}
        </div>
        <div className="combo-list" role="listbox" aria-label={label} aria-multiselectable>
          {visible.map((o, i) => {
            const on = picked.has(o.value)
            return (
              <div key={`${o.group ?? ''}-${o.value}`} role="presentation">
                {o.group && o.group !== visible[i - 1]?.group && <span className="sec multi-group">{o.group}</span>}
                <button
                  role="option"
                  aria-selected={on}
                  className={`combo-opt multi-opt ${on ? 'on' : ''}`}
                  onClick={() => toggle(o.value)}
                >
                  <span className="multi-box" aria-hidden>
                    {on && <CheckIcon size={12} />}
                  </span>
                  <span className="grow">{o.label}</span>
                  {o.hint && <span className="small">{o.hint}</span>}
                </button>
              </div>
            )
          })}
        </div>
      </div>
    </Popover>
  )
}
