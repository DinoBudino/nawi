import { useCallback, useEffect, useState } from 'react'
import {
  api,
  ApiError,
  type CatalogField,
  type CatalogItem,
  type CatalogItemIn,
  type CatalogKind,
  type Coverage,
  type Criterion,
} from '../../api'
import { homeBranch, useSession } from '../../session'

type Props = { onClose: () => void; onChanged: () => void }

const KIND: Record<CatalogKind, { tab: string; one: string; newLabel: string }> = {
  product: { tab: 'Productos', one: 'producto', newLabel: 'Nuevo producto' },
  action: { tab: 'Acciones', one: 'acción de captación', newLabel: 'Nueva acción' },
}

const EMPTY = (kind: CatalogKind): CatalogItemIn => ({
  kind,
  name: '',
  description: '',
  criteria: [],
  priority: 50,
  active: true,
})

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

function valueText(value: number, unit: string | undefined): string {
  const n = value.toLocaleString('es-PE')
  if (unit === 'S/') return `S/ ${n}`
  return unit ? `${n} ${unit}` : n
}

function criterionText(c: Criterion, fields: CatalogField[]): string {
  const f = fields.find((x) => x.field === c.field)
  return `${capitalize(f?.label ?? c.field)} ${c.op === '>=' ? '≥' : '≤'} ${valueText(c.value, f?.unit)}`
}

/** Profitable zones reached: a thin bar plus "64 de 117 zonas". */
function CoverageBar({ coverage, compact, bare }: { coverage: Coverage | undefined; compact?: boolean; bare?: boolean }) {
  if (!coverage) return null
  const pct = coverage.total ? (coverage.applies / coverage.total) * 100 : 0
  const shownPct = coverage.total ? (coverage.shown / coverage.total) * 100 : 0
  return (
    <div className={`coverage ${compact ? 'compact' : ''}`}>
      <div className="coverage-bar" aria-hidden>
        <i className="applies" style={{ width: `${pct}%` }} />
        <i className="shown" style={{ width: `${shownPct}%` }} />
      </div>
      {!bare && (
      <span className="small">
        Cumple en <b>{coverage.applies}</b> de {coverage.total} zonas rentables · aparece en{' '}
        <b>{coverage.shown}</b>
      </span>
      )}
    </div>
  )
}

/** The Caja's products and capture actions, and the zone criteria each one applies to. */
export function CatalogModal({ onClose, onChanged }: Props) {
  const branch = homeBranch(useSession().user)
  const [items, setItems] = useState<CatalogItem[]>([])
  const [fields, setFields] = useState<CatalogField[]>([])
  const [coverage, setCoverage] = useState<Record<number, Coverage>>({})
  const [persistent, setPersistent] = useState(true)
  const [readOnly, setReadOnly] = useState(false)
  const [kind, setKind] = useState<CatalogKind>('product')
  const [editing, setEditing] = useState<{ id: number | null; item: CatalogItemIn } | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const load = useCallback(() => {
    api
      .catalog(branch)
      .then((r) => {
        setItems(r.items)
        setFields(r.fields)
        setPersistent(r.persistent)
        setReadOnly(r.read_only)
        setCoverage(r.coverage)
      })
      .catch(() => setError('No se pudo cargar el catálogo. ¿Está corriendo la API?'))
  }, [branch])
  useEffect(load, [load])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (editing) setEditing(null)
      else onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [editing, onClose])

  const shown = items.filter((i) => i.kind === kind).sort((a, b) => b.priority - a.priority)

  async function run(action: () => Promise<unknown>) {
    setSaving(true)
    setError('')
    try {
      await action()
      load()
      onChanged()
      return true
    } catch (e) {
      setError(e instanceof ApiError && e.detail ? e.detail : 'No se pudo guardar el cambio.')
      return false
    } finally {
      setSaving(false)
    }
  }

  async function save() {
    if (!editing) return
    const item = { ...editing.item, name: editing.item.name.trim() }
    if (item.name.length < 2) return setError('Ponle un nombre de al menos 2 letras.')
    const ok = await run(() =>
      editing.id === null ? api.createCatalogItem(item) : api.updateCatalogItem(editing.id, item),
    )
    if (ok) setEditing(null)
  }

  const toggle = (item: CatalogItem) => run(() => api.updateCatalogItem(item.id, { ...item, active: !item.active }))
  const remove = async (id: number) => {
    if (await run(() => api.deleteCatalogItem(id))) setConfirmDelete(null)
  }
  const startEdit = (id: number | null, item: CatalogItemIn) => {
    setError('')
    setConfirmDelete(null)
    setEditing({ id, item })
  }

  return (
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal card catalog" role="dialog" aria-modal="true" aria-label="Catálogo de productos y acciones">
        <header className="between catalog-head">
          <div>
            <span className="sec">Catálogo de la Caja</span>
            <h2>{editing ? (editing.id === null ? KIND[editing.item.kind].newLabel : `Editar: ${editing.item.name}`) : 'Productos y acciones de captación'}</h2>
          </div>
          <button className="close" onClick={onClose} aria-label="Cerrar catálogo">
            ✕
          </button>
        </header>

        {!persistent && <p className="warn-box">Sin base de datos: los cambios se pierden al reiniciar la API.</p>}
        {readOnly && <p className="hint-box small">Versión de demostración: el catálogo se puede ver, pero no modificar.</p>}
        {error && <p className="error">{error}</p>}

        {editing ? (
          <ItemEditor
            id={editing.id}
            value={editing.item}
            fields={fields}
            siblings={items.filter((i) => i.kind === editing.item.kind && i.id !== editing.id)}
            saving={saving}
            onChange={(item) => setEditing({ ...editing, item })}
            onCancel={() => {
              setEditing(null)
              setError('')
            }}
            onSave={() => void save()}
          />
        ) : (
          <>
            <div className="catalog-toolbar">
              <div className="seg sm" role="tablist" aria-label="Tipo">
                {(['product', 'action'] as CatalogKind[]).map((k) => (
                  <button
                    key={k}
                    role="tab"
                    aria-selected={kind === k}
                    className={kind === k ? 'on' : ''}
                    onClick={() => setKind(k)}
                  >
                    {KIND[k].tab} <span className="count">{items.filter((i) => i.kind === k).length}</span>
                  </button>
                ))}
              </div>
              <p className="small grow">
                En cada zona se recomiendan los que cumplen <b>todas</b> sus condiciones: hasta 3, de mayor a menor
                prioridad.
              </p>
              {!readOnly && (
                <button className="btn primary sm-btn" onClick={() => startEdit(null, EMPTY(kind))}>
                  + {KIND[kind].newLabel}
                </button>
              )}
            </div>

            <ul className="catalog-list">
              {shown.map((item) => (
                <li key={item.id} className={item.active ? '' : 'off'}>
                  <div className="prio-badge" title="Prioridad: si varios aplican, se muestran primero los más altos">
                    <b>{item.priority}</b>
                    <span>prioridad</span>
                  </div>
                  <div className="grow catalog-body">
                    <div className="catalog-name">
                      <b>{item.name}</b>
                      {!item.active && <span className="state-pill">Inactivo</span>}
                    </div>
                    {item.description && <span className="small">{item.description}</span>}
                    <div className="criteria-chips">
                      {item.criteria.length === 0 ? (
                        <span className="crit all">Todas las zonas</span>
                      ) : (
                        item.criteria.map((c, i) => (
                          <span key={i} className="crit">
                            {criterionText(c, fields)}
                          </span>
                        ))
                      )}
                    </div>
                    {item.active && <CoverageBar coverage={coverage[item.id]} compact />}
                  </div>
                  {readOnly ? null : confirmDelete === item.id ? (
                    <div className="row-actions confirm">
                      <span className="small">¿Eliminar?</span>
                      <button className="btn ghost sm-btn" onClick={() => setConfirmDelete(null)}>
                        No
                      </button>
                      <button className="btn danger sm-btn" onClick={() => void remove(item.id)}>
                        Sí, eliminar
                      </button>
                    </div>
                  ) : (
                    <div className="row-actions">
                      <button
                        className={`toggle ${item.active ? 'on' : ''}`}
                        role="switch"
                        aria-checked={item.active}
                        title={item.active ? 'Activo: se recomienda. Clic para desactivar' : 'Inactivo. Clic para activar'}
                        onClick={() => void toggle(item)}
                      >
                        <i />
                      </button>
                      <button className="btn ghost sm-btn" onClick={() => startEdit(item.id, { ...item })}>
                        Editar
                      </button>
                      <button
                        className="icon-btn danger-hover"
                        aria-label={`Eliminar ${item.name}`}
                        title="Eliminar"
                        onClick={() => setConfirmDelete(item.id)}
                      >
                        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden>
                          <path
                            d="M4 7h16M9 7V4h6v3m-8 0 1 13h8l1-13"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.8"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                        </svg>
                      </button>
                    </div>
                  )}
                </li>
              ))}
              {shown.length === 0 && <li className="small empty-row">Aún no hay {KIND[kind].tab.toLowerCase()}.</li>}
            </ul>
          </>
        )}
      </div>
    </div>
  )
}

type EditorProps = {
  id: number | null
  value: CatalogItemIn
  fields: CatalogField[]
  siblings: CatalogItem[] // same kind, to place the priority
  saving: boolean
  onChange: (item: CatalogItemIn) => void
  onCancel: () => void
  onSave: () => void
}

function ItemEditor({ id, value, fields, siblings, saving, onChange, onCancel, onSave }: EditorProps) {
  const branch = homeBranch(useSession().user)
  const [preview, setPreview] = useState<Coverage | null>(null)

  // Live coverage while the criteria change (debounced).
  useEffect(() => {
    const timer = window.setTimeout(() => {
      api
        .previewCatalogItem({ ...value, name: value.name.trim() || 'Vista previa', active: true }, id, branch)
        .then(setPreview)
        .catch(() => setPreview(null))
    }, 300)
    return () => window.clearTimeout(timer)
  }, [value, id, branch])

  const setCriterion = (i: number, patch: Partial<Criterion>) =>
    onChange({ ...value, criteria: value.criteria.map((c, j) => (j === i ? { ...c, ...patch } : c)) })
  const addCriterion = () =>
    onChange({ ...value, criteria: [...value.criteria, { field: fields[0]?.field ?? 'businesses', op: '>=', value: 0 }] })
  const removeCriterion = (i: number) => onChange({ ...value, criteria: value.criteria.filter((_, j) => j !== i) })

  const above = siblings.filter((s) => s.active && s.priority > value.priority).sort((a, b) => a.priority - b.priority)[0]
  const below = siblings.filter((s) => s.active && s.priority <= value.priority).sort((a, b) => b.priority - a.priority)[0]

  return (
    <form
      className="catalog-editor"
      onSubmit={(e) => {
        e.preventDefault()
        onSave()
      }}
    >
      <div className="editor-main">
        <section className="editor-step">
          <h3>
            <span className="step">1</span> Qué es
          </h3>
          <label className="field">
            <span className="label">Nombre</span>
            <input
              className="input"
              value={value.name}
              maxLength={80}
              autoFocus
              placeholder={value.kind === 'product' ? 'Ej.: Crédito Mujer Emprendedora' : 'Ej.: Feria de crédito en el mercado'}
              onChange={(e) => onChange({ ...value, name: e.target.value })}
            />
          </label>
          <label className="field">
            <span className="label">
              Descripción <span className="optional">opcional</span>
            </span>
            <input
              className="input"
              value={value.description}
              maxLength={240}
              placeholder="Para qué sirve o a quién va dirigido"
              onChange={(e) => onChange({ ...value, description: e.target.value })}
            />
          </label>
        </section>

        <section className="editor-step">
          <h3>
            <span className="step">2</span> Dónde se recomienda
          </h3>
          {value.criteria.length === 0 && (
            <p className="small hint-box">Sin condiciones: se recomienda en todas las zonas rentables.</p>
          )}
          {value.criteria.map((c, i) => {
            const f = fields.find((x) => x.field === c.field)
            return (
              <div key={i} className="criterion">
                <span className="joiner">{i === 0 ? 'Si' : 'y'}</span>
                <select
                  className="input"
                  value={c.field}
                  aria-label="Cifra de la zona"
                  onChange={(e) => setCriterion(i, { field: e.target.value as Criterion['field'] })}
                >
                  {fields.map((x) => (
                    <option key={x.field} value={x.field}>
                      {capitalize(x.label)}
                    </option>
                  ))}
                </select>
                <select
                  className="input op"
                  value={c.op}
                  aria-label="Comparación"
                  onChange={(e) => setCriterion(i, { op: e.target.value as Criterion['op'] })}
                >
                  <option value=">=">es al menos</option>
                  <option value="<=">es como máximo</option>
                </select>
                <div className="value-input">
                  {f?.unit === 'S/' && <span className="affix">S/</span>}
                  <input
                    className="input"
                    type="number"
                    step="any"
                    value={c.value}
                    aria-label="Valor"
                    onChange={(e) => setCriterion(i, { value: Number(e.target.value) })}
                  />
                  {f?.unit && f.unit !== 'S/' && <span className="affix">{f.unit}</span>}
                </div>
                <button type="button" className="icon-btn danger-hover" onClick={() => removeCriterion(i)} aria-label="Quitar condición">
                  ✕
                </button>
                {f?.hint && <span className="small criterion-hint">{f.hint}</span>}
              </div>
            )
          })}
          {value.criteria.length < 5 && (
            <button type="button" className="btn ghost sm-btn add-crit" onClick={addCriterion}>
              + Agregar condición
            </button>
          )}
        </section>

        <section className="editor-step">
          <h3>
            <span className="step">3</span> Prioridad
          </h3>
          <div className="priority-row">
            <input
              className="slider"
              type="range"
              min={1}
              max={100}
              value={value.priority}
              style={{ '--fill': `${value.priority}%` } as React.CSSProperties}
              onChange={(e) => onChange({ ...value, priority: Number(e.target.value) })}
              aria-label="Prioridad"
            />
            <b className="prio-value">{value.priority}</b>
          </div>
          <p className="small">
            {above ? `Va después de «${above.name}» (${above.priority})` : 'Va primero'}
            {below ? ` y antes de «${below.name}» (${below.priority}).` : '.'}
          </p>
        </section>
      </div>

      <aside className="editor-side">
        <div className="preview-card">
          <span className="sec">Vista previa</span>
          {preview ? (
            <>
              <div className="preview-number">
                <b>{preview.applies}</b> <span>de {preview.total} zonas rentables cumplen las condiciones</span>
              </div>
              <CoverageBar coverage={preview} bare />
              <p className="small">
                Aparecería en <b>{preview.shown}</b> fichas: en las demás, otros {value.kind === 'product' ? 'productos' : 'acciones'}{' '}
                con más prioridad ocupan los 3 lugares.
              </p>
              {preview.applies === 0 && <p className="warn-box">Ninguna zona cumple estas condiciones.</p>}
            </>
          ) : (
            <p className="small">Calculando…</p>
          )}
        </div>
        <label className="active-row">
          <span>
            <b>Activo</b>
            <span className="small">Si lo apagas, no se recomienda en ninguna zona.</span>
          </span>
          <button
            type="button"
            className={`toggle ${value.active ? 'on' : ''}`}
            role="switch"
            aria-checked={value.active}
            onClick={() => onChange({ ...value, active: !value.active })}
          >
            <i />
          </button>
        </label>
      </aside>

      <footer className="editor-foot">
        <button type="button" className="btn ghost" onClick={onCancel}>
          ← Volver al catálogo
        </button>
        <span className="spacer" />
        <button type="submit" className="btn primary" disabled={saving}>
          {saving ? 'Guardando…' : id === null ? `Crear ${KIND[value.kind].one}` : 'Guardar cambios'}
        </button>
      </footer>
    </form>
  )
}
