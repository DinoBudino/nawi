import { useEffect, useRef, useState } from 'react'
import { api, WEEKDAY_SHORT, type CapturePlan } from '../../api'

type Props = { plan: CapturePlan; onSelect: (h3: string) => void }

type Assumptions = Pick<CapturePlan, 'advisors' | 'days' | 'customers_per_visit' | 'max_visits_per_zone'>

// Same limits as the API (routes/plan.py).
const LIMITS: Record<keyof Assumptions, { min: number; max: number; step: number; label: string; hint: string }> = {
  advisors: { min: 1, max: 20, step: 1, label: 'Asesores', hint: 'Cada asesor visita una zona por día' },
  days: { min: 1, max: 6, step: 1, label: 'Días', hint: 'Días de la semana con visitas (de lunes a sábado)' },
  customers_per_visit: {
    min: 5,
    max: 500,
    step: 10,
    label: 'Clientes por visita',
    hint: 'A cuántos clientes potenciales llega un asesor en un día en una zona',
  },
  max_visits_per_zone: {
    min: 1,
    max: 6,
    step: 1,
    label: 'Máx. visitas por zona',
    hint: 'Tope de visitas por zona en la semana, para repartir el tiempo entre varias zonas',
  },
}

const pick = (p: CapturePlan): Assumptions => ({
  advisors: p.advisors,
  days: p.days,
  customers_per_visit: p.customers_per_visit,
  max_visits_per_zone: p.max_visits_per_zone,
})

/** Weekly plan as a zones × days grid, rebuilt when its assumptions change. */
export function PlanCard({ plan: initial, onSelect }: Props) {
  const [plan, setPlan] = useState(initial)
  const [values, setValues] = useState<Assumptions>(() => pick(initial))
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const first = useRef(true)

  // Rebuild the plan (debounced) with the same filters it was made with.
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    const timer = window.setTimeout(() => {
      setLoading(true)
      setError('')
      api
        .plan({
          inclusion_weight: initial.inclusion_weight,
          max_minutes: initial.max_minutes,
          branch: initial.branch,
          ...values,
        })
        .then((r) => setPlan(r.plan))
        .catch(() => setError('No se pudo recalcular el plan.'))
        .finally(() => setLoading(false))
    }, 350)
    return () => window.clearTimeout(timer)
  }, [values, initial])

  const change = (key: keyof Assumptions, delta: number) => {
    const { min, max } = LIMITS[key]
    setValues((v) => ({ ...v, [key]: Math.min(max, Math.max(min, v[key] + delta)) }))
  }
  const edited = (Object.keys(values) as (keyof Assumptions)[]).some((k) => values[k] !== pick(initial)[k])
  const days = Array.from({ length: plan.days }, (_, i) => i + 1)

  return (
    <div className={`plan ${loading ? 'loading' : ''}`}>
      <div className="h">
        Plan de captación · {plan.advisors} {plan.advisors === 1 ? 'asesor' : 'asesores'} · {plan.total_visits} visitas
      </div>
      <table>
        <thead>
          <tr>
            <th />
            {days.map((d) => (
              <th key={d}>{WEEKDAY_SHORT[d - 1]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {plan.items.map((item) => (
            <tr key={item.h3}>
              <td>
                <button className="zone-link" onClick={() => onSelect(item.h3)}>
                  {item.name}
                </button>
                {item.assigned_to && <span className="plan-assignee">{item.assigned_to}</span>}
              </td>
              {days.map((d) => (
                <td key={d} className="cell">
                  {item.days.includes(d) ? <span className="mark" aria-label="visita" /> : null}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>

      <div className="plan-assumptions">
        <div className="between">
          <span className="sec">Supuestos del plan · editables</span>
          {edited && (
            <button className="text-btn" onClick={() => setValues(pick(initial))}>
              Restablecer
            </button>
          )}
        </div>
        <div className="steppers">
          {(Object.keys(LIMITS) as (keyof Assumptions)[]).map((key) => {
            const { min, max, step, label, hint } = LIMITS[key]
            return (
              <div key={key} className="stepper" title={hint}>
                <span>{label}</span>
                <div>
                  <button
                    aria-label={`Menos ${label.toLowerCase()}`}
                    disabled={values[key] <= min}
                    onClick={() => change(key, -step)}
                  >
                    −
                  </button>
                  <b>{values[key]}</b>
                  <button
                    aria-label={`Más ${label.toLowerCase()}`}
                    disabled={values[key] >= max}
                    onClick={() => change(key, step)}
                  >
                    +
                  </button>
                </div>
              </div>
            )
          })}
        </div>
        {error && <p className="error">{error}</p>}
        <p className="note small">
          Las zonas van por orden de prioridad. Por validar con la tienda en el piloto.
        </p>
      </div>
    </div>
  )
}
