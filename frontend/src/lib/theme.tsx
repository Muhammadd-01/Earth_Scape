import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { api } from './api'
import { useAuth } from './auth'

type Theme = 'dark' | 'light'
type Origin = { clientX: number; clientY: number }
const ThemeCtx = createContext<{ theme: Theme; toggle: (origin?: unknown) => void } | null>(null)

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { user, setUser } = useAuth()
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem('es-theme') as Theme) || 'dark')
  useEffect(() => { if (user?.preferences?.theme) setTheme(user.preferences.theme) }, [user?.preferences?.theme])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('es-theme', theme)
  }, [theme])

  /** Switch theme with an animation: the new theme grows as a circle from the clicked control (View Transitions),
   *  or, where that API is missing, colours cross-fade. `origin` is the click event; without it the circle starts
   *  from the top-right corner where the header switch lives. */
  const toggle = (origin?: unknown) => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    const apply = () => {
      document.documentElement.dataset.theme = next
      flushSync(() => setTheme(next))
    }
    const o = origin && typeof origin === 'object' && 'clientX' in origin ? (origin as Origin) : null
    const x = o?.clientX || window.innerWidth - 80
    const y = o?.clientY || 40
    const doc = document as Document & { startViewTransition?: (cb: () => void) => { ready: Promise<void> } }
    if (reducedMotion()) apply()
    else if (doc.startViewTransition) {
      const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
      const vt = doc.startViewTransition(apply)
      vt.ready.then(() => {
        document.documentElement.animate(
          { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
          { duration: 750, easing: 'cubic-bezier(.65,0,.35,1)', pseudoElement: '::view-transition-new(root)' })
      }).catch(() => undefined)
    } else {
      const root = document.documentElement
      root.classList.add('theme-anim')
      apply()
      window.setTimeout(() => root.classList.remove('theme-anim'), 650)
    }
    if (user) api.patch<any>('/auth/me', { preferences: { theme: next } }).then(setUser).catch(() => undefined)
  }
  return <ThemeCtx.Provider value={{ theme, toggle }}>{children}</ThemeCtx.Provider>
}

export function useTheme() {
  const ctx = useContext(ThemeCtx)
  if (!ctx) throw new Error('useTheme outside provider')
  return ctx
}
