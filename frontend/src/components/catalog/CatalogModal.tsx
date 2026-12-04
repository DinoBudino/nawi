import { useEffect, useState } from 'react'
import { api, type CatalogItem, type CatalogItemIn, type CatalogField, type Criterion } from '../../api'
import { PRODUCT_GROUPS } from '../../views/products'
import { Modal } from '../../views/Modal'
import { Combobox } from '../filters/Combobox'

const PRODUCTS = [...new Set(PRODUCT_GROUPS.flatMap((g) => g.products))]
/** Key of the "new criterion" choice in the list. */
const NEW = '__new__'

/** What the form edits: a criterion with an optional product and an optional action. */
type Draft = { product: string; action: string; description: string; criteria: Criterion[]; priority: number; active: boolean }

const emptyDraft = (): Draft => ({ product: '', action: '', description: '', criteria: [], priority: 50, active: true })

/** A stored item as the form shows it: a product (maybe with its action) or an action alone. */
const toDraft = (i: CatalogItem): Draft => ({
  product: i.kind === 'product' ? i.name : '',
  action: i.kind === 'product' ? (i.action ?? '') : i.name,
  description: i.description,
  criteria: i.criteria,
  priority: i.priority,
  active: i.active,
})

/** Back to the API: a product carries its action; without a product, the action is the item. */
const toItem = (d: Draft): CatalogItemIn => {
  const action = d.action.trim()
  const base = { description: d.description, criteria: d.criteria, priority: d.priority, active: d.active }
  return d.product
    ? { ...base, kind: 'product', name: d.product, action: action || null }
    : { ...base, kind: 'action', name: action, action: null }
}

const label = (i: CatalogItem) => {
  const text = i.kind === 'product' ? (i.action ? `${i.name} → ${i.action}` : i.name) : `Sin producto → ${i.name}`
  return i.active ? text : `${text} · apagado`
}

export function CatalogModal({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const [items, setItems] = useState<CatalogItem[]>([])
  const [fields, setFields] = useState<CatalogField[]>([])
  // The id of the criterion being edited, or NEW.
  const [choice, setChoice] = useState(NEW)
  const [draft, setDraft] = useState<Draft>(emptyDraft())
  const [readOnly, setReadOnly] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')

  const sorted = [...items].sort((a, b) => b.priority - a.priority || a.id - b.id)
  const editing = items.find((i) => String(i.id) === choice)
  // A product has a single criterion: the ones already used elsewhere are not offered again.
  const taken = new Set(items.filter((i) => i.kind === 'product' && i.id !== editing?.id).map((i) => i.name))
  const actionNames = [...new Set(items.map((i) => (i.kind === 'product' ? i.action : i.name)).filter(Boolean))] as string[]

  const show = (next: string, all: CatalogItem[] = items) => {
    setChoice(next)
    const found = all.find((i) => String(i.id) === next)
    setDraft(found ? toDraft(found) : emptyDraft())
    setSaved('')
    setError('')
  }

  useEffect(() => {
    api
      .catalog()
      .then((r) => {
        setItems(r.items)
        setFields(r.fields.filter((f) => f.field !== 'competitors'))
        setReadOnly(r.read_only)
        const first = [...r.items].sort((a, b) => b.priority - a.priority)[0]
        show(first ? String(first.id) : NEW, r.items)
      })
      .catch((e: Error) => setError(e.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const change = (patch: Partial<Draft>) => {
    setDraft((d) => ({ ...d, ...patch }))
    setSaved('')
  }
  const criterion = (index: number, patch: Partial<Criterion>) =>
    change({ criteria: draft.criteria.map((c, i) => (i === index ? { ...c, ...patch } : c)) })

  const save = async () => {
    if (!draft.product && draft.action.trim().length < 2) {
      setError('Elige un producto o escribe una acción de captación (al menos uno de los dos).')
      return
    }
    setBusy(true)
    setError('')
    try {
      const body = toItem(draft)
      const item = editing ? await api.updateCatalogItem(editing.id, body) : await api.createCatalogItem(body)
      const all = [...items.filter((i) => i.id !== item.id), item]
      setItems(all)
      show(String(item.id), all)
      setSaved('Criterio guardado.')
      onChanged()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo guardar')
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!editing) return
    setBusy(true)
    setError('')
    try {
      await api.deleteCatalogItem(editing.id)
      const all = items.filter((i) => i.id !== editing.id)
      setItems(all)
      const next = [...all].sort((a, b) => b.priority - a.priority)[0]
      show(next ? String(next.id) : NEW, all)
      setSaved('Criterio eliminado.')
      onChanged()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo eliminar')
    } finally {
      setBusy(false)
    }
  }

  const options = [
    ...sorted.map((i) => ({ value: String(i.id), label: label(i) })),
    { value: NEW, label: '+ Nuevo criterio' },
  ]
  const productOptions = [
    { value: '', label: 'Sin producto' },
    ...PRODUCTS.filter((p) => !taken.has(p)).map((p) => ({ value: p, label: p })),
  ]

  return (
    <Modal title="Criterios" onClose={onClose} helpText="Cada criterio indica en qué zonas aplica y qué hacer allí. El producto («Qué ofrecer») y la acción («Cómo captarla») son opcionales, pero debes elegir al menos uno. La zona debe cumplir todas las condiciones.">
      {readOnly && (
        <p className="small" role="note">
          Esta versión publicada es de solo lectura: puedes ver los criterios, pero no guardarlos.
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {saved && <p role="status">{saved}</p>}
      <div className="catalog-basic-grid">
        <div className="field">
          <span className="label">Criterio</span>
          <Combobox label="Criterio" searchable portal value={choice} onChange={(v) => show(v)} options={options} />
        </div>
        <fieldset className="catalog-product-field" disabled={busy || readOnly}>
          <div className="field">
            <span className="label">Producto (opcional)</span>
            <Combobox
              label="Producto"
              searchable
              portal
              value={draft.product}
              onChange={(v) => change({ product: v })}
              options={productOptions}
            />
          </div>
        </fieldset>
      </div>
      <form
        className="product-form"
        onSubmit={(e) => {
          e.preventDefault()
          void save()
        }}
      >
        <fieldset disabled={busy || readOnly}>
          <div className="catalog-basic-grid">
            <label className="field">
              <span className="label">Acción de captación (opcional{draft.product ? ', una por producto' : ''})</span>
              <input
                className="input"
                list="catalog-actions"
                value={draft.action}
                maxLength={120}
                placeholder="Ej.: Feria de crédito en el mercado"
                onChange={(e) => change({ action: e.target.value })}
              />
              <datalist id="catalog-actions">
                {actionNames.map((a) => (
                  <option key={a} value={a} />
                ))}
              </datalist>
            </label>
            <label className="field">
              <span className="label">Descripción</span>
              <input
                className="input"
                value={draft.description}
                maxLength={240}
                onChange={(e) => change({ description: e.target.value })}
              />
            </label>
          </div>
          <h3>Condiciones de la zona</h3>
          {draft.criteria.length === 0 && (
            <p className="small">Sin condiciones adicionales: todas las zonas con estimación confiable y margen positivo.</p>
          )}
          {draft.criteria.map((c, i) => (
            <div className="product-criterion" key={i}>
              <select
                className="input"
                aria-label="Cifra de la zona"
                value={c.field}
                onChange={(e) => criterion(i, { field: e.target.value as Criterion['field'] })}
              >
                {fields.map((f) => (
                  <option key={f.field} value={f.field}>
                    {f.label}
                    {f.unit ? ` (${f.unit})` : ''}
                  </option>
                ))}
              </select>
              <select
                className="input"
                aria-label="Comparación"
                value={c.op}
                onChange={(e) => criterion(i, { op: e.target.value as Criterion['op'] })}
              >
                <option value=">=">Al menos</option>
                <option value="<=">Como máximo</option>
              </select>
              <input
                className="input"
                aria-label="Valor"
                type="number"
                step="any"
                required
                value={c.value}
                onChange={(e) => criterion(i, { value: Number(e.target.value) })}
              />
              <button
                type="button"
                className="btn ghost"
                onClick={() => change({ criteria: draft.criteria.filter((_, j) => i !== j) })}
              >
                Quitar
              </button>
            </div>
          ))}
          {draft.criteria.length < 5 && (
            <button
              type="button"
              className="btn ghost"
              onClick={() => change({ criteria: [...draft.criteria, { field: 'businesses', op: '>=', value: 0 }] })}
            >
              Agregar condición
            </button>
          )}
          <label className="field">
            <span className="label">Prioridad (1–100)</span>
            <input
              className="input"
              type="number"
              min={1}
              max={100}
              required
              value={draft.priority}
              onChange={(e) => change({ priority: Number(e.target.value) })}
            />
          </label>
          <label className="check">
            <input type="checkbox" checked={draft.active} onChange={(e) => change({ active: e.target.checked })} /> Usar
            este criterio en las zonas
          </label>
          <div className="row">
            {editing && (
              <button type="button" className="btn ghost" onClick={() => void remove()}>
                Eliminar criterio
              </button>
            )}
            <button className="btn primary" type="submit">
              {busy ? 'Guardando…' : 'Guardar criterio'}
            </button>
          </div>
        </fieldset>
      </form>
    </Modal>
  )
}
