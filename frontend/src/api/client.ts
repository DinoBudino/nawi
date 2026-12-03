import type {
  AssistantContext,
  AssistantResponse,
  BranchesResponse,
  CatalogItem,
  CatalogItemIn,
  CatalogResponse,
  Coverage,
  PlanResponse,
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

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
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

function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined) search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

// Requests go to /api/*; Vite proxies them to the Python API in development.
export const api = {
  zones: (filters: ZoneFilters = {}) => request<ZonesResponse>(`/api/zones${query(filters)}`),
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
  ask: (message: string, context: AssistantContext = {}, signal?: AbortSignal) =>
    request<AssistantResponse>('/api/assistant', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, context }),
      signal,
    }),
}
