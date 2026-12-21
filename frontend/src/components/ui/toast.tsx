import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { CheckCircle2, Info, TriangleAlert, X, XCircle } from 'lucide-react'

type Tone = 'success' | 'error' | 'info' | 'warning'
interface Toast { id: number; tone: Tone; title: string; message?: string }
const ToastCtx = createContext<{ push: (t: Omit<Toast, 'id'>) => void } | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const dismiss = (id: number) => setToasts((t) => t.filter((x) => x.id !== id))
  const push = useCallback((t: Omit<Toast, 'id'>) => {
    const id = Date.now() + Math.random()
    setToasts((all) => [...all.slice(-3), { ...t, id }])
    setTimeout(() => dismiss(id), t.tone === 'error' ? 7000 : 4500)
  }, [])
  const icon = { success: <CheckCircle2 className="h-4 w-4 text-success" />, error: <XCircle className="h-4 w-4 text-critical" />, info: <Info className="h-4 w-4 text-info" />, warning: <TriangleAlert className="h-4 w-4 text-warning" /> }
  return (
    <ToastCtx.Provider value={{ push }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-80 flex-col gap-2" aria-live="polite">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div key={t.id} layout initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }}
              className="card pointer-events-auto flex items-start gap-3 p-3.5" role={t.tone === 'error' ? 'alert' : 'status'}>
              {icon[t.tone]}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{t.title}</p>
                {t.message && <p className="mt-0.5 break-words text-xs text-fg-2">{t.message}</p>}
              </div>
              <button aria-label="Dismiss" onClick={() => dismiss(t.id)} className="text-fg-2 hover:text-fg"><X className="h-3.5 w-3.5" /></button>
            </motion.div>
          ))}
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
  }
}
