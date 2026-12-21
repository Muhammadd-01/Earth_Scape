import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from './api'
import { useAuth } from './auth'

type Theme = 'dark' | 'light'
const ThemeCtx = createContext<{ theme: Theme; toggle: () => void } | null>(null)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { user, setUser } = useAuth()
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem('es-theme') as Theme) || 'dark')
  useEffect(() => { if (user?.preferences?.theme) setTheme(user.preferences.theme) }, [user?.preferences?.theme])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('es-theme', theme)
  }, [theme])
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    if (user) api.patch<any>('/auth/me', { preferences: { theme: next } }).then(setUser).catch(() => undefined)
  }
  return <ThemeCtx.Provider value={{ theme, toggle }}>{children}</ThemeCtx.Provider>
}

export function useTheme() {
  const ctx = useContext(ThemeCtx)
  if (!ctx) throw new Error('useTheme outside provider')
  return ctx
}
