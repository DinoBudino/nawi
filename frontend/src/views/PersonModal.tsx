import { useCallback, useEffect, useState } from 'react'
import {
  api,
  ApiError,
  type ClientDetailResponse,
  type ProspectDetailResponse,
  type RccDebt,
} from '../api'
import { useSession } from '../session'
import {
  formatDate,
  formatSoles,
  RATING_CLASS,
  STATUS_CLASS,
  STATUS_LABELS,
} from './labels'
import { ActivityForm, ActivityHistory } from './ActivityPanel'
import { Modal } from './Modal'
import { LoadingState } from './LoadingState'

type Target = { kind: 'client'; operation: string } | { kind: 'prospect'; dni: string }

/** A portfolio client or an RCC prospect: contact, loan, RCC debts, history and new activity. */
export function PersonModal({ target, onClose, onRecorded }: { target: Target; onClose: () => void; onRecorded?: () => void }) {
  const { user } = useSession()
  const [data, setData] = useState<ClientDetailResponse | ProspectDetailResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    const load = target.kind === 'client' ? api.client(target.operation) : api.prospect(target.dni)
    load.then(setData).catch((e: unknown) => setError(e instanceof ApiError ? (e.detail ?? e.message) : 'Error'))
  }, [target, version])

  const recorded = useCallback(() => {
    setVersion((v) => v + 1)
    onRecorded?.()
  }, [onRecorded])

  const person = data && ('client' in data ? data.client : data.prospect)
  const client = data && 'client' in data ? data.client : null
  return (
    <Modal
      title={person?.full_name ?? 'Cargando…'}
      kicker={client ? `Cliente · operación ${client.operation}` : 'Potencial cliente (RCC)'}
      onClose={onClose}
      wide
    >
      {error && <p className="error">{error}</p>}
      {!data && !error && <LoadingState label="Cargando persona…" />}
      {person && (
        <div className="person">
          <section className="person-contact">
            <span className="tag synthetic" title="Persona inventada: no llamar">
              SINTÉTICO
            </span>
            <dl className="facts">
              <div>
                <dt>DNI</dt>
                <dd className="mono">{person.dni}</dd>
              </div>
              <div>
                <dt>Teléfono</dt>
                <dd className="mono">{person.phone}</dd>
              </div>
              <div>
                <dt>Zona</dt>
                <dd>{'zone_name' in person ? (person.zone_name ?? '—') : ((data as ClientDetailResponse).zone_name ?? '—')}</dd>
              </div>
              {client && (
                <div>
                  <dt>Asesor</dt>
                  <dd>{client.advisor_name ?? '—'}</dd>
                </div>
              )}
            </dl>
          </section>
          {client && (
            <section className="block">
              <h3>
                {client.product}{' '}
                <span className={`level ${STATUS_CLASS[client.accounting_status]}`}>
                  {STATUS_LABELS[client.accounting_status]}
                </span>
              </h3>
              <dl className="facts grid4">
                <Fact label="Saldo" value={formatSoles(client.balance)} />
                <Fact label="Desembolsado" value={formatSoles(client.disbursed_amount)} />
                <Fact label="Cuota" value={formatSoles(client.installment_amount)} />
                <Fact label="Tasa (TEA)" value={`${client.interest_rate.toFixed(1)} %`} />
                <Fact label="Desembolso" value={formatDate(client.disbursed_on)} />
                <Fact label="Cuotas pagadas" value={`${client.installments_paid} de ${client.term_installments}`} />
                <Fact label="Días de atraso" value={String(client.days_past_due)} />
                <Fact label="Cancelación" value={formatDate(client.cancelled_on)} />
                <Fact label="N.º de cuenta" value={client.account_number} mono />
                <Fact label="Cuenta del crédito" value={client.ledger_account} mono />
                <Fact label="Tienda" value={client.branch} />
                <Fact label="Sede" value={client.sede} />
              </dl>
              <div className="small">
                Saldos: vigente {formatSoles(client.balance_current)} · vencido {formatSoles(client.balance_overdue)} ·
                judicial {formatSoles(client.balance_judicial)} · refinanciado {formatSoles(client.balance_refinanced)}
              </div>
            </section>
          )}
          {user.role === 'jefe_zonal' && <RccTable rows={data!.rcc} />}
          {user.role === 'asesor' && <ActivityForm target={{ dni: person.dni }} onRecorded={recorded} />}
          <ActivityHistory rows={data!.activities} empty="Aún no hay gestiones con esta persona." />
        </div>
      )}
    </Modal>
  )
}

function Fact({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd className={mono ? 'mono' : undefined}>{value}</dd>
    </div>
  )
}

function RccTable({ rows }: { rows: RccDebt[] }) {
  return (
    <section className="block">
      <h3>Deudas en el sistema financiero (RCC sintético)</h3>
      {rows.length === 0 ? (
        <p className="small">Sin deudas vigentes reportadas.</p>
      ) : (
        <div className="table-wrap">
          <table className="ztable">
            <thead>
              <tr>
                <th><span className="th">Entidad</span></th>
                <th><span className="th">Tipo</span></th>
                <th className="n"><span className="th">Saldo</span></th>
                <th><span className="th">Calificación</span></th>
                <th className="n"><span className="th">Días atraso</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((d, i) => (
                <tr key={i} className="static">
                  <td>{d.entity}</td>
                  <td>{d.credit_type}</td>
                  <td className="n">{formatSoles(d.balance)}</td>
                  <td>
                    <span className={`level ${RATING_CLASS[d.rating] ?? ''}`}>{d.rating}</span>
                  </td>
                  <td className="n">{d.days_past_due}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
