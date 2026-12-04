import { useEffect, useState } from 'react'
import { api, type CatalogItem, type CatalogItemIn, type CatalogField, type Criterion } from '../../api'
import { PRODUCT_GROUPS } from '../../views/products'
import { Modal } from '../../views/Modal'
import { Combobox } from '../filters/Combobox'

const PRODUCTS = [...new Set(PRODUCT_GROUPS.flatMap((g) => g.products))]
const empty = (name: string): CatalogItemIn => ({
  kind: 'product', name, description: '', criteria: [], priority: 50, active: true,
})

export function CatalogModal({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const [items, setItems] = useState<CatalogItem[]>([])
  const [fields, setFields] = useState<CatalogField[]>([])
  const [name, setName] = useState(PRODUCTS[0])
  const [draft, setDraft] = useState<CatalogItemIn>(empty(PRODUCTS[0]))
  const [readOnly, setReadOnly] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    api.catalog().then((r) => {
      setItems(r.items)
      setFields(r.fields.filter((f) => f.field !== 'competitors'))
      setReadOnly(r.read_only)
      setDraft(r.items.find((i) => i.kind === 'product' && i.name === PRODUCTS[0]) ?? empty(PRODUCTS[0]))
    }).catch((e: Error) => setError(e.message))
  }, [])
  const choose = (value: string) => {
    setName(value)
    setDraft(items.find((i) => i.kind === 'product' && i.name === value) ?? empty(value))
    setSaved(false)
    setError('')
  }
  const change = (patch: Partial<CatalogItemIn>) => {
    setDraft((d) => ({ ...d, ...patch }))
    setSaved(false)
  }
  const criterion = (index: number, patch: Partial<Criterion>) =>
    change({ criteria: draft.criteria.map((c, i) => i === index ? { ...c, ...patch } : c) })
  const save = async () => {
    setBusy(true)
    setError('')
    try {
      const existing = items.find((i) => i.kind === 'product' && i.name === name)
      const item = existing ? await api.updateCatalogItem(existing.id, draft) : await api.createCatalogItem(draft)
      setItems((all) => [...all.filter((i) => i.id !== item.id), item])
      setSaved(true)
      onChanged()
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo guardar') }
    finally { setBusy(false) }
  }
  return <Modal title="Criterios por producto" onClose={onClose}>
    <p className="small">Selecciona un producto de la Caja y define en qué zonas se recomienda. Debe cumplir todas las condiciones.</p>
    <Combobox label="Producto" searchable value={name} onChange={choose}
      options={PRODUCTS.map((p) => ({ value: p, label: p }))} />
    {error && <p className="error" role="alert">{error}</p>}
    {saved && <p role="status">Criterios guardados.</p>}
    <form className="catalog-editor" onSubmit={(e) => { e.preventDefault(); void save() }}>
      <fieldset disabled={busy || readOnly}>
        <label className="field"><span className="label">Descripción</span>
          <input className="input" value={draft.description} maxLength={240} onChange={(e) => change({ description: e.target.value })} />
        </label>
        <h3>Condiciones de la zona</h3>
        {draft.criteria.length === 0 && <p className="small">Sin condiciones adicionales: todas las zonas con estimación confiable y margen positivo.</p>}
        {draft.criteria.map((c, i) => <div className="criterion" key={i}>
          <select className="input" aria-label="Cifra de la zona" value={c.field} onChange={(e) => criterion(i, { field: e.target.value as Criterion['field'] })}>
            {fields.map((f) => <option key={f.field} value={f.field}>{f.label}{f.unit ? ` (${f.unit})` : ''}</option>)}
          </select>
          <select className="input" aria-label="Comparación" value={c.op} onChange={(e) => criterion(i, { op: e.target.value as Criterion['op'] })}>
            <option value=">=">Al menos</option><option value="<=">Como máximo</option>
          </select>
          <input className="input" aria-label="Valor" type="number" step="any" required value={c.value} onChange={(e) => criterion(i, { value: Number(e.target.value) })} />
          <button type="button" className="btn ghost" onClick={() => change({ criteria: draft.criteria.filter((_, j) => i !== j) })}>Quitar</button>
        </div>)}
        {draft.criteria.length < 5 && <button type="button" className="btn ghost" onClick={() => change({ criteria: [...draft.criteria, { field: 'businesses', op: '>=', value: 0 }] })}>Agregar condición</button>}
        <label className="field"><span className="label">Prioridad del producto (1–100)</span>
          <input className="input" type="number" min={1} max={100} required value={draft.priority} onChange={(e) => change({ priority: Number(e.target.value) })} />
        </label>
        <label><input type="checkbox" checked={draft.active} onChange={(e) => change({ active: e.target.checked })} /> Recomendar este producto</label>
        <div className="row"><button className="btn primary" type="submit">{busy ? 'Guardando…' : 'Guardar criterios'}</button></div>
      </fieldset>
    </form>
  </Modal>
}
