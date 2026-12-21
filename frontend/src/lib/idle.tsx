import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from './auth'
import { notify } from '../components/ui/toast'

const ACTIVITY = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'pointermove'] as const
const KEY = 'es-last-activity'

/**
 * Ends the session after the administrator-configured period without user activity (session_idle_minutes,
 * from the server). Activity is shared across tabs through localStorage, so working in one tab keeps the
 * others signed in. A warning appears one minute before sign-out.
 */
export function useIdleLogout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const warned = useRef(false)
  const minutes = user?.session_idle_minutes ?? 0

  useEffect(() => {
    if (!user || !minutes) return
    const limit = minutes * 60_000
    let lastWrite = 0
    const touch = () => {
      const now = Date.now()
      warned.current = false
      if (now - lastWrite > 5000) { lastWrite = now; try { localStorage.setItem(KEY, String(now)) } catch { /* storage blocked */ } }
    }
    touch()
    ACTIVITY.forEach((e) => window.addEventListener(e, touch, { passive: true }))
    const timer = setInterval(() => {
      let last = Date.now()
      try { last = Number(localStorage.getItem(KEY)) || last } catch { /* storage blocked */ }
      const idle = Date.now() - last
      if (idle >= limit) {
        clearInterval(timer)
        logout().finally(() => {
          navigate('/login', { replace: true })
          notify({ tone: 'info', title: 'Signed out for your security', message: `You were inactive for ${minutes} minutes. Sign in again to continue.`, duration: 15000 })
        })
      } else if (idle >= limit - 60_000 && !warned.current) {
        warned.current = true
        notify({ tone: 'warning', title: 'You will be signed out in 1 minute', message: 'Move the mouse or press a key to stay signed in.', duration: 55_000 })
      }
    }, 10_000)
    return () => { clearInterval(timer); ACTIVITY.forEach((e) => window.removeEventListener(e, touch)) }
  }, [user, minutes, logout, navigate])
}
