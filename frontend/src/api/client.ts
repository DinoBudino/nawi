import type {
  BusinessesResponse,
  UnplacedBusinessesResponse,
  FieldBusiness,
  FieldBusinessIn,
  Activity,
  ActivityIn,
  Assignment,
  AssignmentInput,
  Team,
  TeamInput,
  AssignmentsResponse,
  AssistantContext,
  AssistantResponse,
  BranchesResponse,
  CatalogItem,
  CatalogItemIn,
  CatalogResponse,
  Coverage,
  ClientDetailResponse,
  PlanResponse,
  PortfolioFilters,
  PortfolioResponse,
  ProgressResponse,
  ProspectDetailResponse,
  ProspectsResponse,
  RankingPage,
  RankingPageQuery,
  User,
  ZoneDetailResponse,
  ZoneFilters,
  ZonesResponse,
} from './types'

export class ApiError extends Error {
  readonly status: number
  readonly url: string
  readonly detail: string | null // the API's explanation, when it sends one

  constructor(status: number, url: string, detail: string | null = null) {
    super(detail ?? `${status} ${url}`)
    this.status = status
    this.url = url
    this.detail = detail
  }
}

/** Fired when the session expired, so the app can show the sign-in screen again. */
export const UNAUTHORIZED_EVENT = 'nawi:unauthorized'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { credentials: 'same-origin', ...init })
  if (response.status === 401 && !url.startsWith('/api/auth/')) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null
    throw new ApiError(response.status, url, typeof body?.detail === 'string' ? body.detail : null)
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T)
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

type QueryValue = string | number | boolean | null | undefined
function query(params: Record<string, QueryValue | QueryValue[]>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== null && item !== undefined && item !== '') search.append(key, String(item))
    }
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

// Requests go to /api/*; Vite proxies them to the Python API in development.
export const api = {
  zones: (filters: ZoneFilters = {}) => request<ZonesResponse>(`/api/zones${query(filters)}`),
  ranking: (params: RankingPageQuery & { offset: number; page_size: number }) =>
    request<RankingPage>('/api/zones/ranking', json('POST', params)),
  zone: (h3: string, inclusionWeight?: number, branch?: string | null) =>
    request<ZoneDetailResponse>(
      `/api/zones/${encodeURIComponent(h3)}${query({ inclusion_weight: inclusionWeight, branch })}`,
    ),
  branches: () => request<BranchesResponse>('/api/branches'),
  plan: (
    params: {
      inclusion_weight?: number
      max_minutes?: number | null
      branch?: string | null
      advisors?: number
      days?: number
      customers_per_visit?: number
      max_visits_per_zone?: number
    } = {},
  ) =>
    request<PlanResponse>(`/api/plan${query(params)}`),
  catalog: (branch?: string | null) => request<CatalogResponse>(`/api/catalog${query({ branch })}`),
  previewCatalogItem: (item: CatalogItemIn, itemId: number | null, branch?: string | null) =>
    request<Coverage>(`/api/catalog/preview${query({ item_id: itemId, branch })}`, json('POST', item)),
  createCatalogItem: (item: CatalogItemIn) => request<CatalogItem>('/api/catalog', json('POST', item)),
  updateCatalogItem: (id: number, item: CatalogItemIn) =>
    request<CatalogItem>(`/api/catalog/${id}`, json('PUT', item)),
  deleteCatalogItem: (id: number) => request<void>(`/api/catalog/${id}`, { method: 'DELETE' }),
  // sign-in
  login: (username: string, password: string) =>
    request<User>('/api/auth/login', json('POST', { username, password })),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  me: () => request<User>('/api/auth/me'),
  // synthetic pilot
  portfolio: (filters: PortfolioFilters = {}) =>
    request<PortfolioResponse>(`/api/portfolio${query(filters)}`),
  client: (operation: string) =>
    request<ClientDetailResponse>(`/api/portfolio/${encodeURIComponent(operation)}`),
  prospects: (params: { h3?: string | null; limit?: number; offset?: number } = {}) =>
    request<ProspectsResponse>(`/api/prospects${query(params)}`),
  prospect: (dni: string) => request<ProspectDetailResponse>(`/api/prospects/${encodeURIComponent(dni)}`),
  recordActivity: (body: ActivityIn) => request<Activity>('/api/activities', json('POST', body)),
  activities: (limit = 50) => request<Activity[]>(`/api/activities${query({ limit })}`),
  assignments: () => request<AssignmentsResponse>('/api/assignments'),
  assign: (body: AssignmentInput) =>
    request<Assignment>('/api/assignments', json('POST', body)),
  unassign: (id: number) => request<void>(`/api/assignments/${id}`, { method: 'DELETE' }),
  editAssignment: (id: number, body: AssignmentInput) => request<Assignment>(`/api/assignments/${id}`, json('PUT', body)),
  saveTeam: (id: number | null, body: TeamInput) => request<Team>(id === null ? '/api/teams' : `/api/teams/${id}`, json(id === null ? 'POST' : 'PUT', body)),
  progress: (period?: string | null) => request<ProgressResponse>(`/api/progress${query({ period })}`),
  zoneBusinesses: (h3: string) => request<BusinessesResponse>(`/api/zones/${encodeURIComponent(h3)}/businesses`),
  businessActivities: (h3: string, ruc: string) =>
    request<Activity[]>(`/api/zones/${encodeURIComponent(h3)}/businesses/${encodeURIComponent(ruc)}/activities`),
  unplacedBusinesses: (h3: string) =>
    request<UnplacedBusinessesResponse>(`/api/zones/${encodeURIComponent(h3)}/unplaced-businesses`),
  recordFieldBusiness: (h3: string, body: FieldBusinessIn) =>
    request<FieldBusiness>(`/api/zones/${encodeURIComponent(h3)}/field-businesses`, json('POST', body)),
  deleteFieldBusiness: (id: number) => request<void>(`/api/zones/field-businesses/${id}`, { method: 'DELETE' }),
  ask: (message: string, context: AssistantContext = {}, signal?: AbortSignal) =>
    request<AssistantResponse>('/api/assistant', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, context }),
      signal,
    }),
}
