/** PaySplit API client — relative /api base (Vite proxy → FastAPI). */

const BASE = '/api'

export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, detail: unknown) {
    // FastAPI errors: string detail, {message}, or 422 detail: [{msg}, …]
    let message: string
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail))
      message =
        detail
          .map((d) => (d as { msg?: string })?.msg)
          .filter(Boolean)
          .join(' · ') || 'Request failed'
    else message = (detail as { message?: string })?.message ?? 'Request failed'
    super(message)
    this.status = status
    this.detail = detail
  }
}

function tokens() {
  return {
    access: localStorage.getItem('ps_access'),
    refresh: localStorage.getItem('ps_refresh'),
  }
}

export function setTokens(access: string, refresh: string) {
  localStorage.setItem('ps_access', access)
  localStorage.setItem('ps_refresh', refresh)
}

export function clearTokens() {
  localStorage.removeItem('ps_access')
  localStorage.removeItem('ps_refresh')
}

async function tryRefresh(): Promise<boolean> {
  const { refresh } = tokens()
  if (!refresh) return false
  try {
    const res = await fetch(`${BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    })
    if (!res.ok) return false
    const data = await res.json()
    setTokens(data.access_token, data.refresh_token)
    return true
  } catch {
    return false
  }
}

export async function api<T = unknown>(
  path: string,
  options: { method?: string; body?: unknown; auth?: boolean } = {},
): Promise<T> {
  const { method = 'GET', body, auth = true } = options
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (auth) {
    const { access } = tokens()
    if (access) headers['Authorization'] = `Bearer ${access}`
  }

  let res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (res.status === 401 && auth && (await tryRefresh())) {
    const { access } = tokens()
    headers['Authorization'] = `Bearer ${access}`
    res = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  }

  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new ApiError(res.status, data.detail ?? data)
  return data as T
}

export const apiGet = <T>(path: string) => api<T>(path)
export const apiPost = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: 'POST', body })
export const apiPatch = <T>(path: string, body: unknown) =>
  api<T>(path, { method: 'PATCH', body })
export const apiDelete = (path: string) => api<void>(path, { method: 'DELETE' })
