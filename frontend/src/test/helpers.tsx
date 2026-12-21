import type { ReactNode } from 'react'
import { vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from '../lib/auth'
import { ThemeProvider } from '../lib/theme'
import { WsProvider } from '../lib/ws'
import { ToastProvider } from '../components/ui/toast'

export const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

/** Route table for a stubbed fetch: first matching [method, path-prefix] wins; unmatched → 404. */
export function stubFetch(routes: [string, string, (req: Request) => Response | Promise<Response>][]) {
  const calls: { method: string; url: string; auth: string | null }[] = []
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url
    const method = (init?.method || 'GET').toUpperCase()
    const headers = new Headers(init?.headers)
    calls.push({ method, url, auth: headers.get('Authorization') })
    const path = url.replace(/^https?:\/\/[^/]+/, '')
    for (const [m, prefix, handler] of routes) {
      if (m === method && path.startsWith(prefix)) return handler(new Request('http://x' + path, { method, headers, body: init?.body as BodyInit }))
    }
    return json({ detail: 'Not found' }, 404)
  })
  vi.stubGlobal('fetch', fn)
  return { fn, calls }
}

class FakeWebSocket {
  onopen: (() => void) | null = null
  onmessage: ((e: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  readyState = 0
  url: string
  constructor(url: string) { this.url = url }
  send() {}
  close() { this.onclose?.() }
}

export function renderTree(ui: ReactNode, path = '/') {
  vi.stubGlobal('WebSocket', FakeWebSocket)
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <ThemeProvider>
            <WsProvider>
              <ToastProvider>{ui}</ToastProvider>
            </WsProvider>
          </ThemeProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  )
}

export const ANALYST_PERMISSIONS = ['datasets:read', 'data:explore', 'data:export', 'jobs:read', 'analytics:run', 'ml:read',
  'predictions:run', 'anomalies:read', 'anomalies:investigate', 'reports:create', 'reports:read', 'alerts:read',
  'alerts:personal', 'support:create', 'stream:read', 'profile:manage']

export const user = (role: 'ADMIN' | 'ANALYST', permissions: string[]) => ({
  id: 'u1', email: `${role.toLowerCase()}@test.local`, full_name: role === 'ADMIN' ? 'Test Admin' : 'Test Analyst', role,
  permissions, is_active: true, preferences: { theme: 'dark' }, created_at: '2026-01-01T00:00:00Z',
})
