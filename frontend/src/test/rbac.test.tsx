import { describe, expect, it } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import App from '../App'
import { NAV } from '../components/layout/nav'
import { ANALYST_PERMISSIONS, json, renderTree, stubFetch, user } from './helpers'

// Mirrors ADMIN_ONLY_PERMISSIONS in backend/app/core/security.py
const ADMIN_PERMISSIONS = [...ANALYST_PERMISSIONS, 'users:manage', 'roles:manage', 'datasets:manage', 'ingestion:configure',
  'jobs:execute', 'ml:manage', 'alerts:configure', 'monitoring:read', 'settings:manage', 'support:manage', 'stream:control',
  'backups:manage', 'audit:read']

function session(role: 'ADMIN' | 'ANALYST', perms: string[]) {
  stubFetch([
    ['POST', '/api/auth/refresh', () => json({ access_token: 't-' + role })],
    ['GET', '/api/auth/me', () => json(user(role, perms))],
    ['GET', '/api/notifications', () => json({ items: [], unread: 0, total: 0 })],
    ['GET', '/api/support/tickets', () => json({ items: [], total: 0, page: 1, pages: 1 })],
  ])
}

describe('role-based navigation', () => {
  it('hides administrator sections from analysts', async () => {
    session('ANALYST', ANALYST_PERMISSIONS)
    render(renderTree(<App />, '/support'))
    const nav = await screen.findByRole('navigation', { name: /main/i })
    for (const item of NAV) {
      const shown = within(nav).queryByText(item.label)
      if (ANALYST_PERMISSIONS.includes(item.permission)) expect(shown, item.label).toBeInTheDocument()
      else expect(shown, item.label).toBeNull()
    }
  })

  it('shows every section to administrators', async () => {
    session('ADMIN', ADMIN_PERMISSIONS)
    render(renderTree(<App />, '/support'))
    const nav = await screen.findByRole('navigation', { name: /main/i })
    for (const item of NAV) expect(within(nav).getByText(item.label)).toBeInTheDocument()
  })

  it('blocks direct navigation to an admin route for analysts', async () => {
    session('ANALYST', ANALYST_PERMISSIONS)
    render(renderTree(<App />, '/users'))
    expect(await screen.findByText('Access restricted')).toBeInTheDocument()
  })

  it('redirects signed-out visitors to the login page', async () => {
    stubFetch([['POST', '/api/auth/refresh', () => json({ detail: 'none' }, 401)]])
    render(renderTree(<App />, '/users'))
    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  })
})
