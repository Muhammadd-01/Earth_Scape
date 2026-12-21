// HTTP client: attaches the in-memory access token, refreshes it once on 401 using the
// httpOnly refresh cookie, and normalises errors.

export class ApiError extends Error {
  status: number
  errors?: { field: string; message: string }[]
  constructor(status: number, message: string, errors?: { field: string; message: string }[]) {
    super(message)
    this.status = status
    this.errors = errors
  }
}

let accessToken: string | null = null
let refreshing: Promise<string | null> | null = null
let onSessionLost: (() => void) | null = null

export const tokenStore = {
  get: () => accessToken,
  set: (t: string | null) => { accessToken = t },
  onLost: (fn: () => void) => { onSessionLost = fn },
}

export async function refreshAccessToken(): Promise<string | null> {
  if (!refreshing) {
    refreshing = fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin' })
      .then(async (r) => {
        if (!r.ok) return null
        const body = await r.json()
        accessToken = body.access_token
        return accessToken
      })
      .catch(() => null)
      .finally(() => { setTimeout(() => { refreshing = null }, 0) })
  }
  return refreshing
}

type Opts = Omit<RequestInit, 'body'> & { body?: unknown; params?: Record<string, unknown>; raw?: boolean }

export function buildQuery(params?: Record<string, unknown>): string {
  if (!params) return ''
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    if (Array.isArray(v)) v.forEach((x) => q.append(k, String(x)))
    else q.append(k, String(v))
  }
  const s = q.toString()
  return s ? `?${s}` : ''
}

async function request<T>(path: string, opts: Opts = {}, retry = true): Promise<T> {
  const headers = new Headers(opts.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  let body: BodyInit | undefined
  if (opts.body instanceof FormData) body = opts.body
  else if (opts.body !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(opts.body)
  }
  let res: Response
  try {
    res = await fetch(`/api${path}${buildQuery(opts.params)}`, { ...opts, headers, body, credentials: 'same-origin' })
  } catch {
    throw new ApiError(0, NETWORK_MESSAGE)
  }
  if (res.status === 401 && retry && !path.startsWith('/auth/login') && !path.startsWith('/auth/refresh')) {
    const t = await refreshAccessToken()
    if (t) return request<T>(path, opts, false)
    accessToken = null
    onSessionLost?.()
  }
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    let errors
    try {
      const j = await res.json()
      message = typeof j.detail === 'string' ? j.detail : message
      errors = j.errors
    } catch { /* non-JSON error body */ }
    throw new ApiError(res.status, message, errors)
  }
  if (opts.raw) return res as unknown as T
  if (res.status === 204) return undefined as T
  const ct = res.headers.get('content-type') || ''
  return (ct.includes('application/json') ? res.json() : res.text()) as Promise<T>
}

export const api = {
  get: <T>(path: string, params?: Record<string, unknown>) => request<T>(path, { method: 'GET', params }),
  post: <T>(path: string, body?: unknown, params?: Record<string, unknown>) => request<T>(path, { method: 'POST', body, params }),
  put: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PATCH', body }),
  del: <T>(path: string, params?: Record<string, unknown>) => request<T>(path, { method: 'DELETE', params }),
  upload: <T>(path: string, form: FormData) => request<T>(path, { method: 'POST', body: form }),
}

/** Download an authenticated file (exports, reports) and save it with the server-provided name. */
export async function downloadFile(path: string, params?: Record<string, unknown>, fallbackName = 'download') {
  const res = await request<Response>(path, { method: 'GET', params, raw: true })
  const blob = await res.blob()
  const cd = res.headers.get('content-disposition') || ''
  const name = /filename="?([^";]+)"?/.exec(cd)?.[1] || fallbackName
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const NETWORK_MESSAGE = "We couldn't reach the EarthScape server. Check your connection and try again."
const GENERIC = 'Something went wrong. Please try again in a moment.'
const BY_STATUS: Record<number, string> = {
  0: NETWORK_MESSAGE,
  401: 'Your session has ended. Please sign in again.',
  403: "You don't have permission to do that.",
  404: "We couldn't find what you were looking for. It may have been removed.",
  408: 'The request took too long. Please try again.',
  413: 'That file is too large to upload.',
  429: 'Too many attempts. Please wait a minute and try again.',
}
// Anything that looks like code, a stack trace or an internal identifier is never shown to users.
const TECHNICAL = /traceback|exception|error:|errno|stack|\bat \w+ \(|undefined|null|nan\b|object object|pydantic|mongo|bson|hdfs:\/\/|webhdfs|sql|syntax|\.py\b|\.tsx?\b|line \d+|[{}<>]|0x[0-9a-f]+|failed to fetch|networkerror|typeerror|referenceerror/i

/** A message that is safe and helpful to show to users. Server messages written for people (e.g. "Email already
 *  registered") pass through; status codes, validation internals and technical text become plain language. */
export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status >= 500) return GENERIC
    if (e.errors?.length) {
      const items = e.errors.slice(0, 3).map((x) => `${humanField(x.field)}: ${clean(x.message) ?? 'invalid value'}`)
      return `Please check ${items.join('; ')}.`
    }
    const m = clean(e.message)
    if (m && !/^request failed/i.test(m)) return m
    return BY_STATUS[e.status] ?? (e.status === 422 || e.status === 400 ? 'Some of the information entered is not valid. Please check the form.' : GENERIC)
  }
  if (e instanceof TypeError) return NETWORK_MESSAGE
  return GENERIC
}

function clean(msg?: string): string | null {
  if (!msg) return null
  const m = msg.trim()
  if (!m || m.length > 220 || TECHNICAL.test(m)) return null
  return m.charAt(0).toUpperCase() + m.slice(1)
}

function humanField(f: string) {
  const last = f.split('.').pop() || f
  return last.replace(/_/g, ' ')
}
