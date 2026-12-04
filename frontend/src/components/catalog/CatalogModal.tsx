import { useEffect, useState } from 'react'
import { api, type CatalogItem, type CatalogItemIn, type CatalogField, type Criterion } from '../../api'
import { PRODUCT_GROUPS } from '../../views/products'
import { Modal } from '../../views/Modal'
import { Combobox } from '../filters/Combobox'

type Kind = CatalogItemIn['kind']

const PRODUCTS = [...new Set(PRODUCT_GROUPS.flatMap((g) => g.products))]
/** Key of the "new action" choice: actions are named by the Caja, not picked from a list. */
const NEW_ACTION = '__new__'

const empty = (kind: Kind, name: string): CatalogItemIn => ({
  kind, name, description: '', criteria: [], priority: 50, active: true,
})

const INTRO: Record<Kind, string> = {
  product: 'Selecciona un producto de la Caja y define en qué zonas se recomienda («Qué ofrecer»). Debe cumplir todas las condiciones.',
  action: 'Define cómo captar en cada zona («Cómo captarla»): nombra la acción y en qué zonas aplica. Debe cumplir todas las condiciones.',
}

export function CatalogModal({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const [items, setItems] = useState<CatalogItem[]>([])
  const [fields, setFields] = useState<CatalogField[]>([])
  const [kind, setKind] = useState<Kind>('product')
  // The product name, or the id of the action being edited (NEW_ACTION for a new one).
  const [choice, setChoice] = useState(PRODUCTS[0])
  const [draft, setDraft] = useState<CatalogItemIn>(empty('product', PRODUCTS[0]))
  const [readOnly, setReadOnly] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')

  const actions = items.filter((i) => i.kind === 'action').sort((a, b) => b.priority - a.priority)
  const productItem = (name: string) => items.find((i) => i.kind === 'product' && i.name === name)
  const editing: CatalogItem | undefined =
    kind === 'product' ? productItem(choice) : actions.find((a) => String(a.id) === choice)

  const show = (nextKind: Kind, nextChoice: string, all: CatalogItem[] = items) => {
    setKind(nextKind)
    setChoice(nextChoice)
    const found =
      nextKind === 'product'
        ? all.find((i) => i.kind === 'product' && i.name === nextChoice)
        : all.find((i) => i.kind === 'action' && String(i.id) === nextChoice)
    setDraft(found ?? empty(nextKind, nextKind === 'product' ? nextChoice : ''))
    setSaved('')
    setError('')
  }

  useEffect(() => {
    api.catalog().then((r) => {
      setItems(r.items)
      setFields(r.fields.filter((f) => f.field !== 'competitors'))
      setReadOnly(r.read_only)
      // Open on the first product the Caja already configured, else the first of the list.
      const first = r.items.find((i) => i.kind === 'product' && PRODUCTS.includes(i.name))
      show('product', first?.name ?? PRODUCTS[0], r.items)
    }).catch((e: Error) => setError(e.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const switchKind = (next: Kind) => {
    if (next === kind) return
    if (next === 'product') {
      const first = items.find((i) => i.kind === 'product' && PRODUCTS.includes(i.name))
      show('product', first?.name ?? PRODUCTS[0])
    } else {
      show('action', actions[0] ? String(actions[0].id) : NEW_ACTION)
    }
  }

  const change = (patch: Partial<CatalogItemIn>) => {
    setDraft((d) => ({ ...d, ...patch }))
    setSaved('')
  }
  const criterion = (index: number, patch: Partial<Criterion>) =>
    change({ criteria: draft.criteria.map((c, i) => i === index ? { ...c, ...patch } : c) })

  const save = async () => {
    setBusy(true)
    setError('')
    try {
      const item = editing ? await api.updateCatalogItem(editing.id, draft) : await api.createCatalogItem(draft)
      setItems((all) => [...all.filter((i) => i.id !== item.id), item])
      if (kind === 'action') setChoice(String(item.id))
      setSaved(kind === 'product' ? 'Criterios guardados.' : 'Acción guardada.')
      onChanged()
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo guardar') }
    finally { setBusy(false) }
  }

  const remove = async () => {
    if (!editing || kind !== 'action') return
    setBusy(true)
    setError('')
    try {
      await api.deleteCatalogItem(editing.id)
      const all = items.filter((i) => i.id !== editing.id)
      setItems(all)
      const next = all.filter((i) => i.kind === 'action').sort((a, b) => b.priority - a.priority)[0]
      show('action', next ? String(next.id) : NEW_ACTION, all)
      setSaved('Acción eliminada.')
      onChanged()
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo eliminar') }
    finally { setBusy(false) }
  }

  const options =
    kind === 'product'
      ? PRODUCTS.map((p) => ({ value: p, label: productItem(p) ? `${p} · configurado` : p }))
      : [
          ...actions.map((a) => ({ value: String(a.id), label: a.active ? a.name : `${a.name} · apagada` })),
          { value: NEW_ACTION, label: '+ Nueva acción' },
        ]

  return <Modal title="Criterios" onClose={onClose}>
    <div className="seg sm" role="tablist" aria-label="Qué editar">
      <button type="button" role="tab" aria-selected={kind === 'product'} className={kind === 'product' ? 'on' : ''} onClick={() => switchKind('product')}>Productos</button>
      <button type="button" role="tab" aria-selected={kind === 'action'} className={kind === 'action' ? 'on' : ''} onClick={() => switchKind('action')}>Acciones de captación</button>
    </div>
    <p className="small">{INTRO[kind]}</p>
    <Combobox label={kind === 'product' ? 'Producto' : 'Acción'} searchable value={choice}
      onChange={(v) => show(kind, v)} options={options} />
    {error && <p className="error" role="alert">{error}</p>}
    {saved && <p role="status">{saved}</p>}
    <form className="product-form" onSubmit={(e) => { e.preventDefault(); void save() }}>
      <fieldset disabled={busy || readOnly}>
        {kind === 'action' && <label className="field"><span className="label">Nombre de la acción</span>
          <input className="input" value={draft.name} required maxLength={120} placeholder="Ej.: Feria de crédito en el mercado"
            onChange={(e) => change({ name: e.target.value })} />
        </label>}
        <label className="field"><span className="label">Descripción</span>
          <input className="input" value={draft.description} maxLength={240} onChange={(e) => change({ description: e.target.value })} />
        </label>
        <h3>Condiciones de la zona</h3>
        {draft.criteria.length === 0 && <p className="small">Sin condiciones adicionales: todas las zonas con estimación confiable y margen positivo.</p>}
        {draft.criteria.map((c, i) => <div className="product-criterion" key={i}>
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
        <label className="field"><span className="label">Prioridad (1–100)</span>
          <input className="input" type="number" min={1} max={100} required value={draft.priority} onChange={(e) => change({ priority: Number(e.target.value) })} />
        </label>
        <label className="check"><input type="checkbox" checked={draft.active} onChange={(e) => change({ active: e.target.checked })} />
          {kind === 'product' ? ' Recomendar este producto' : ' Sugerir esta acción'}
        </label>
        <div className="row">
          {kind === 'action' && editing && <button type="button" className="btn ghost" onClick={() => void remove()}>Eliminar acción</button>}
          <button className="btn primary" type="submit">{busy ? 'Guardando…' : kind === 'product' ? 'Guardar criterios' : 'Guardar acción'}</button>
        </div>
      </fieldset>
    </form>
  </Modal>
}
