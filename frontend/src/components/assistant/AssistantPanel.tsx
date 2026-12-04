import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, type AssistantContext, type AssistantResponse, type MapAction, type Role, type Zone } from '../../api'
import { useSession } from '../../session'
import { ChevronRightIcon, SendIcon } from '../icons'
import { PiggyBankMascot } from './PiggyBankMascot'
import { PlanCard } from './PlanCard'
import { compareTarget } from './questions'
import { ToolCalls } from './ToolCalls'

type Message =
  | { from: 'user'; text: string }
  | { from: 'assistant'; text: string; response?: AssistantResponse; about?: string | null }

/** A question asked from outside the chat (e.g. the card's "Comparar"); `id` makes repeats count. */
export type AssistantRequest = { id: number; text: string }

/** What the assistant offers each role: advisors work the zones their leader hands them, the
 * leader plans the week, the zonal head oversees the sede's tiendas. */
const GREETING: Record<Role, string> = {
  asesor:
    'Hola. Puedo mostrarte tus zonas asignadas, explicar por qué cada una es prioritaria y qué producto ofrecer en ella.',
  lider:
    'Hola. Puedo buscar zonas de tu tienda, explicar cada resultado, ver quién tiene cada zona y armar el plan de captación de la semana.',
  jefe_zonal:
    'Hola. Puedo buscar y comparar las zonas de la sede, ubicarlas en el mapa y explicar cada resultado con los datos del modelo.',
}
const MY_ZONES = '¿Cuáles son mis zonas asignadas?'

/** The chat shows plain text: drop markdown bold and list markers the model may still emit. */
function plainText(text: string): string {
  return text.replaceAll('**', '').replace(/^\s*(?:[-*•]|\d+[.)])\s+/gm, '')
}

const PLAN_STARTER = 'Arma el plan de captación de la semana'

/** Questions about the zone whose card is open. */
function zoneQuestions(zone: Zone, ranking: Zone[]): string[] {
  const out = zone.is_profitable
    ? [`¿Por qué ${zone.name} es prioritaria?`, `¿Qué producto ofrecer en ${zone.name}?`]
    : [`¿Por qué ${zone.name} no es rentable?`]
  const other = compareTarget(zone, ranking)
  if (other) out.push(`Compara ${zone.name} con ${other.name}`)
  return out
}

/** First questions, built from what is on screen: the open zone, the ranking and the branch. */
function starters(role: Role, zones: Zone[], branch: string | null | undefined, selected: Zone | null): string[] {
  const out: string[] = selected ? zoneQuestions(selected, zones) : []
  if (role === 'asesor') out.push(MY_ZONES)
  else if (role === 'jefe_zonal' || !branch) out.push('Zonas con más actividad económica de la sede')
  else out.push(`Zonas con más actividad económica cerca de ${branch}`)
  const [first, second] = zones
  if (!selected && first) out.push(`¿Por qué ${first.name} es la primera?`)
  if (!selected && first && second) out.push(`Compara ${first.name} con ${second.name}`)
  if (role === 'lider') out.push(PLAN_STARTER)
  return [...new Set(out)].slice(0, 4)
}

/** The zone an answer was about: the card it opened, else the card open when it was asked. */
function answerAbout(response: AssistantResponse, openWhenAsked: string | null): string | null {
  for (const a of response.actions) if (a.action === 'select_zone') return a.h3
  return openWhenAsked
}

type Props = {
  zones: Zone[]
  selectedZone: Zone | null
  request: AssistantRequest | null
  context: AssistantContext
  onActions: (actions: MapAction[]) => void
  onSelectZone: (h3: string) => void
  onBusyChange: (busy: boolean) => void
  /** The panel can be hidden; it stays mounted so the conversation is kept. */
  open: boolean
  onClose: () => void
}

export function AssistantPanel({
  zones,
  selectedZone,
  request,
  context,
  onActions,
  onSelectZone,
  onBusyChange,
  open,
  onClose,
}: Props) {
  const { user } = useSession()
  const role = user.role
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const controller = useRef<AbortController | null>(null)
  const bottom = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, pending])
  useEffect(() => {
    onBusyChange(pending !== null)
  }, [pending, onBusyChange])

  const append = (message: Message) => setMessages((current) => [...current, message])

  async function ask(question: string) {
    const text = question.trim()
    if (!text || pending) return
    setDraft('')
    append({ from: 'user', text })
    setPending(text)
    controller.current = new AbortController()
    try {
      const response = await api.ask(text, context, controller.current.signal)
      onActions(response.actions)
      const about = answerAbout(response, context.selected_zone ?? null)
      append({ from: 'assistant', text: response.answer, response, about })
    } catch (error) {
      const stopped = error instanceof DOMException && error.name === 'AbortError'
      append({
        from: 'assistant',
        text: stopped ? 'Detuve la consulta.' : 'No pude conectar con la API. ¿Está corriendo `uv run nawi api`?',
      })
    } finally {
      setPending(null)
      controller.current = null
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (pending) controller.current?.abort()
    else void ask(draft)
  }

  // Questions asked from outside the chat (the card's "Comparar" button).
  const askRef = useRef(ask)
  useEffect(() => {
    askRef.current = ask
  })
  const lastRequest = useRef<number | null>(null)
  useEffect(() => {
    if (!request || request.id === lastRequest.current) return
    lastRequest.current = request.id
    void askRef.current(request.text)
  }, [request])

  const lastResponse = [...messages].reverse().find((m) => m.from === 'assistant' && m.response)
  // The last answer's follow-ups, unless the user has since opened another zone's card:
  // then the chips ask about that zone.
  let followUps: string[] = []
  if (lastResponse?.from === 'assistant') {
    followUps =
      selectedZone && lastResponse.about !== selectedZone.h3
        ? // Only the leader plans; after a plan, do not offer to build the same plan again.
          [...zoneQuestions(selectedZone, zones), ...(role === 'lider' && !lastResponse.response?.plan ? [PLAN_STARTER] : [])]
        : (lastResponse.response?.suggestions ?? [])
    // Never offer the question that was just answered.
    const lastAsked = [...messages].reverse().find((m) => m.from === 'user')?.text
    const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()
    if (lastAsked) followUps = followUps.filter((s) => !same(s, lastAsked))
  }

  return (
    <aside className={`assistant-panel ${open ? '' : 'closed'}`} aria-label="Asistente Ñawi" aria-hidden={!open} inert={!open}>
      <header>
        <span className="live" aria-hidden />
        <b>Asistente Ñawi</b>
        <span className="spacer" />
        <span className="small">IA · GPT-4o mini</span>
        <button className="icon-btn" onClick={onClose} title="Ocultar el asistente" aria-label="Ocultar el asistente">
          <ChevronRightIcon size={18} />
        </button>
      </header>

      <div className="conversation" aria-live="polite">
        <div className="assistant-reply">
          <span className="assistant-avatar"><PiggyBankMascot /></span>
          <div className="bubble assistant">{GREETING[role]}</div>
        </div>
        {messages.length === 0 && (
          <>
            <span className="sec">Prueba preguntar</span>
            {starters(role, zones, context.branch, selectedZone).map((s) => (
              <button key={s} className="sugg" onClick={() => void ask(s)}>
                {s}
              </button>
            ))}
          </>
        )}

        {messages.map((m, i) =>
          m.from === 'user' ? (
            <div key={i} className="bubble user">
              {m.text}
            </div>
          ) : (
            <div key={i} className="turn">
              {m.response && m.response.tool_calls.length > 0 && (
                <ToolCalls calls={m.response.tool_calls} elapsedMs={m.response.elapsed_ms} />
              )}
              <div className="assistant-reply">
                <span className="assistant-avatar"><PiggyBankMascot /></span>
                <div className="bubble assistant">{plainText(m.text)}</div>
              </div>
              {m.response?.plan && <PlanCard plan={m.response.plan} onSelect={onSelectZone} />}
              {m.response && (
                <span className="basis">
                  {m.response.mode === 'demo' ? 'Modo demo (sin clave de IA)' : 'GPT-4o mini'}
                  {m.response.synthetic && ' · datos sintéticos'}
                </span>
              )}
            </div>
          ),
        )}

        {pending && (
          <>
            <ToolCalls calls={[]} running />
            <div className="small typing">●●● El asistente está escribiendo</div>
          </>
        )}

        {!pending && followUps.length > 0 && (
          <div className="chips">
            {followUps.map((s) => (
              <button key={s} className="chip outline" onClick={() => void ask(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
        <div ref={bottom} />
      </div>

      <form onSubmit={submit}>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Pregunta o pide algo sobre el mapa…"
          disabled={pending !== null}
          aria-label="Pregunta al asistente"
        />
        <button className={pending ? 'stop' : ''} aria-label={pending ? 'Detener' : 'Enviar'}>
          {pending ? '■' : <SendIcon size={18} />}
        </button>
      </form>
      <p className="disclaimer">Responde solo con datos de Ñawi y puede equivocarse: revisa la ficha de cada zona.</p>
    </aside>
  )
}
