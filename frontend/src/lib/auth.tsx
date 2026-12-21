import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, refreshAccessToken, tokenStore } from './api'
import type { User } from './types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string, remember: boolean) => Promise<void>
  register: (data: { email: string; full_name: string; password: string; organization?: string; accept_privacy: boolean }) => Promise<void>
  logout: () => Promise<void>
  setUser: (u: User) => void
  can: (permission: string) => boolean
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const qc = useQueryClient()

  useEffect(() => {
    tokenStore.onLost(() => { setUser(null); qc.clear() })
    // Restore the session from the httpOnly refresh cookie.
    refreshAccessToken()
      .then(async (t) => { if (t) setUser(await api.get<User>('/auth/me')) })
      .finally(() => setLoading(false))
  }, [qc])

  // Refresh the access token shortly before it expires (15 min tokens).
  useEffect(() => {
    if (!user) return
    const id = setInterval(() => { refreshAccessToken() }, 12 * 60 * 1000)
    return () => clearInterval(id)
  }, [user])

  const login = useCallback(async (email: string, password: string, remember: boolean) => {
    const res = await api.post<{ access_token: string; user: User }>('/auth/login', { email, password, remember })
    tokenStore.set(res.access_token)
    setUser(res.user)
  }, [])

  const register = useCallback(async (data: { email: string; full_name: string; password: string; organization?: string; accept_privacy: boolean }) => {
    const res = await api.post<{ access_token: string; user: User }>('/auth/register', data)
    tokenStore.set(res.access_token)
    setUser(res.user)
  }, [])

  const logout = useCallback(async () => {
    try { await api.post('/auth/logout') } finally {
      tokenStore.set(null)
      setUser(null)
      qc.clear()
    }
  }, [qc])

  const can = useCallback((p: string) => !!user?.permissions.includes(p), [user])
  const value = useMemo(() => ({ user, loading, login, register, logout, setUser, can }), [user, loading, login, register, logout, can])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth outside AuthProvider')
  return ctx
}
