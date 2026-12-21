import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import clsx from 'clsx'
import { BellRing, CheckCircle2, Info, OctagonAlert, ShieldAlert, TriangleAlert, X, XCircle } from 'lucide-react'

/** Notification kinds: the four UI outcomes plus the four alert severities used by the alert engine. */
export type Tone = 'success' | 'error' | 'info' | 'warning' | 'critical' | 'high' | 'medium' | 'low'
export interface ToastInput { tone: Tone; title: string; message?: string; meta?: string; duration?: number }
interface Toast extends ToastInput { id: number }

const STYLE: Record<Tone, { icon: ReactNode; bar: string; chip: string; label: string }> = {
  success: { icon: <CheckCircle2 className="h-4 w-4" />, bar: 'from-success to-success/30', chip: 'bg-success/15 text-success', label: 'Success' },
  error: { icon: <XCircle className="h-4 w-4" />, bar: 'from-critical to-critical/30', chip: 'bg-critical/15 text-critical', label: 'Error' },
  warning: { icon: <TriangleAlert className="h-4 w-4" />, bar: 'from-warning to-warning/30', chip: 'bg-warning/15 text-warning', label: 'Warning' },
  info: { icon: <Info className="h-4 w-4" />, bar: 'from-info to-info/30', chip: 'bg-info/15 text-info', label: 'Info' },
  critical: { icon: <OctagonAlert className="h-4 w-4" />, bar: 'from-critical to-sun-2', chip: 'bg-critical/15 text-critical', label: 'Critical alert' },
  high: { icon: <ShieldAlert className="h-4 w-4" />, bar: 'from-sun-2 to-warning/40', chip: 'bg-sun-2/15 text-sun-2', label: 'High alert' },
  medium: { icon: <BellRing className="h-4 w-4" />, bar: 'from-primary to-sand/40', chip: 'bg-primary/15 text-primary-2', label: 'Medium alert' },
  low: { icon: <Info className="h-4 w-4" />, bar: 'from-sand to-info/30', chip: 'bg-sand/20 text-sand', label: 'Low alert' },
}
const DURATION: Record<Tone, number> = { success: 4500, info: 5000, warning: 6500, error: 7000, low: 6000, medium: 7000, high: 9000, critical: 12000 }

// Module-level bus so code outside React (API client, global error handlers, WebSocket) can notify.
let pushRef: ((t: ToastInput) => void) | null = null
export function notify(t: ToastInput) { pushRef?.(t) }

const ToastCtx = createContext<{ push: (t: ToastInput) => void } | null>(null)

function ToastCard({ t, onClose }: { t: Toast; onClose: () => void }) {
  const st = STYLE[t.tone]
  const total = t.duration ?? DURATION[t.tone]
  const [paused, setPaused] = useState(false)
  const left = useRef(total)
  const started = useRef(performance.now())
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    if (paused) { left.current -= performance.now() - started.current; return }
    started.current = performance.now()
    const id = setTimeout(() => close.current(), Math.max(0, left.current))
    return () => clearTimeout(id)
  }, [paused])
  const isAlert = ['critical', 'high', 'medium', 'low'].includes(t.tone)
  return (
    <motion.div layout initial={{ opacity: 0, x: 60, scale: 0.92 }} animate={{ opacity: 1, x: 0, scale: 1 }} exit={{ opacity: 0, x: 80, scale: 0.9, transition: { duration: 0.2 } }}
      transition={{ type: 'spring', stiffness: 380, damping: 28 }}
      onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}
      className={clsx('card pointer-events-auto relative overflow-hidden rounded-[20px]! p-0', t.tone === 'critical' && 'ring-1 ring-critical/50')}
      role={t.tone === 'error' || t.tone === 'critical' ? 'alert' : 'status'}>
      <span className={clsx('absolute inset-y-0 left-0 w-1 bg-gradient-to-b', st.bar)} aria-hidden />
      <div className="flex items-start gap-3 py-3 pl-4 pr-3">
        <motion.span initial={{ scale: 0, rotate: -40 }} animate={{ scale: 1, rotate: 0 }} transition={{ type: 'spring', stiffness: 500, damping: 15, delay: 0.05 }}
          className={clsx('mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full', st.chip, t.tone === 'critical' && 'animate-pulse')}>{st.icon}</motion.span>
        <div className="min-w-0 flex-1">
          {isAlert && <p className={clsx('mb-0.5 text-[10px] font-semibold uppercase tracking-[0.12em]', st.chip.split(' ')[1])}>{st.label}</p>}
          <p className="text-sm font-semibold leading-snug">{t.title}</p>
          {t.message && <p className="mt-0.5 line-clamp-3 break-words text-xs text-fg-2">{t.message}</p>}
          {t.meta && <p className="mt-1 text-[10px] text-fg-2/80">{t.meta}</p>}
        </div>
        <button aria-label="Dismiss notification" onClick={onClose} className="rounded-full p-1 text-fg-2 transition hover:rotate-90 hover:bg-surface-2 hover:text-fg"><X className="h-3.5 w-3.5" /></button>
      </div>
      <span className={clsx('absolute bottom-0 left-0 h-[2px] w-full origin-left bg-gradient-to-r', st.bar)}
        style={{ animation: `toast-progress ${total}ms linear forwards`, animationPlayState: paused ? 'paused' : 'running' }} aria-hidden />
    </motion.div>
  )
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const recent = useRef(new Map<string, number>())
  const push = useCallback((t: ToastInput) => {
    // De-duplicate identical notifications arriving together (e.g. an alert broadcast and its notification).
    const key = `${t.tone}|${t.title}|${t.message ?? ''}`
    const now = Date.now()
    if ((recent.current.get(key) ?? 0) > now - 5000) return
    recent.current.set(key, now)
    const id = now + Math.random()
    setToasts((all) => [...all.slice(-3), { ...t, id }])
  }, [])
  useEffect(() => { pushRef = push; return () => { pushRef = null } }, [push])
  return (
    <ToastCtx.Provider value={{ push }}>
      {children}
      <div className="pointer-events-none fixed right-3 top-3 z-[90] flex w-[min(24rem,calc(100vw-1.5rem))] flex-col gap-2.5 sm:right-5 sm:top-5" aria-live="polite">
        <AnimatePresence initial={false}>
          {toasts.map((t) => <ToastCard key={t.id} t={t} onClose={() => dismiss(t.id)} />)}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastCtx)
  if (!ctx) throw new Error('useToast outside provider')
  return {
    success: (title: string, message?: string) => ctx.push({ tone: 'success', title, message }),
    error: (title: string, message?: string) => ctx.push({ tone: 'error', title, message }),
    info: (title: string, message?: string) => ctx.push({ tone: 'info', title, message }),
    warning: (title: string, message?: string) => ctx.push({ tone: 'warning', title, message }),
    alert: (severity: 'critical' | 'high' | 'medium' | 'low', title: string, message?: string, meta?: string) => ctx.push({ tone: severity, title, message, meta }),
  }
}
