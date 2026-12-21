import { forwardRef, useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { AnimatePresence, animate, motion } from 'framer-motion'
import clsx from 'clsx'
import { AlertTriangle, ChevronLeft, ChevronRight, Database, Info, Loader2, RefreshCw, X } from 'lucide-react'
import { SEVERITY_COLOR } from '../../lib/format'
import type { ResultSource } from '../../lib/types'

// ------------------------------------------------------------------ Button
type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
export const Button = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean; icon?: ReactNode; size?: 'sm' | 'md' }>(
  ({ variant = 'primary', loading, icon, size = 'md', className, children, disabled, ...rest }, ref) => (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={clsx(
        'inline-flex items-center justify-center gap-2 rounded-[10px] font-medium transition-[background-color,box-shadow,filter,border-color,transform] active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap',
        size === 'sm' ? 'h-8 px-3 text-xs' : 'h-9 px-4 text-sm',
        variant === 'primary' && 'btn-shine bg-gradient-to-r from-primary via-primary to-sun-2 bg-[length:160%_100%] bg-left text-on-primary shadow-sm hover:bg-right hover:-translate-y-px hover:shadow-[var(--es-glow)] [transition:background-position_.5s_ease,box-shadow_.2s,transform_.15s]',
        variant === 'secondary' && 'border border-line bg-surface-2 text-fg hover:-translate-y-px hover:border-primary/60',
        variant === 'ghost' && 'text-fg-2 hover:bg-surface-2 hover:text-fg',
        variant === 'danger' && 'bg-critical text-white hover:brightness-110',
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  ),
)
Button.displayName = 'Button'

// ------------------------------------------------------------------ Card
export function Card({ title, subtitle, actions, children, className, bodyClass }: { title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string }) {
  return (
    <motion.section className={clsx('card sheen flex flex-col', className)} initial={{ opacity: 0, y: 22, scale: 0.97 }} whileInView={{ opacity: 1, y: 0, scale: 1 }}
      viewport={{ once: true, margin: '-40px' }} transition={{ type: 'spring', stiffness: 170, damping: 22, mass: 0.9 }}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-3.5">
          <div className="min-w-0">
            {title && <h2 className="flex items-center gap-2 truncate text-sm font-semibold"><span className="h-3.5 w-1 shrink-0 rounded-full bg-gradient-to-b from-primary to-sun-2" aria-hidden />{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-fg-2">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={clsx('flex-1 p-5', bodyClass)}>{children}</div>
    </motion.section>
  )
}

// ------------------------------------------------------------------ Page header
export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight"><TypeText text={title} speed={34} /></h1>
        {description && <motion.p className="mt-1 max-w-3xl text-sm text-fg-2" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(0.9, title.length * 0.034) + 0.1, duration: 0.5 }}>{description}</motion.p>}
        <motion.span className="mt-2 block h-[2px] w-24 origin-left rounded-full bg-gradient-to-r from-primary via-sand to-transparent" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ delay: 0.15, duration: 0.9, ease: [0.16, 1, 0.3, 1] }} aria-hidden />
      </div>
      {actions && <motion.div className="flex flex-wrap items-center gap-2" initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.2, type: 'spring', stiffness: 220, damping: 24 }}>{actions}</motion.div>}
    </div>
  )
}

// ------------------------------------------------------------------ Typing text
const prefersReducedMotion = () => typeof window === 'undefined' || typeof window.matchMedia !== 'function' || window.matchMedia('(prefers-reduced-motion: reduce)').matches
/**
 * Types `text` out character by character with a blinking sun-gold caret. Layout never shifts: an invisible copy
 * reserves the final size. Screen readers get the full text at once. With reduced motion the text appears instantly.
 */
export function TypeText({ text, speed = 32, delay = 0, caret = true, className }: { text: string; speed?: number; delay?: number; caret?: boolean; className?: string }) {
  const [n, setN] = useState(() => (prefersReducedMotion() ? text.length : 0))
  useEffect(() => {
    if (prefersReducedMotion()) { setN(text.length); return }
    setN(0)
    let i = 0
    let iv: ReturnType<typeof setInterval> | undefined
    const t = setTimeout(() => { iv = setInterval(() => { i += 1; setN(i); if (i >= text.length && iv) clearInterval(iv) }, speed) }, delay)
    return () => { clearTimeout(t); if (iv) clearInterval(iv) }
  }, [text, speed, delay])
  const done = n >= text.length
  if (done && !caret) return <span className={className}>{text}</span>
  if (done) return <span className={className}>{text}<span className="type-caret done" aria-hidden /></span>
  return (
    <span className={clsx('relative inline-block', className)}>
      <span className="sr-only">{text}</span>
      <span aria-hidden className="invisible before:content-[attr(data-t)]" data-t={text} />
      <span aria-hidden className="absolute inset-0 before:content-[attr(data-t)]" data-t={text.slice(0, n)}>{caret && <span className="type-caret" />}</span>
    </span>
  )
}

// ------------------------------------------------------------------ Badge
const TONES: Record<string, string> = {
  success: 'bg-success/15 text-success', warning: 'bg-warning/15 text-warning', critical: 'bg-critical/15 text-critical',
  info: 'bg-info/15 text-info', neutral: 'bg-surface-2 text-fg-2', primary: 'bg-primary/15 text-primary-2', sand: 'bg-sand/15 text-sand',
}
export function Badge({ tone = 'neutral', children, className }: { tone?: keyof typeof TONES | string; children: ReactNode; className?: string }) {
  return <span className={clsx('pop-in inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium', TONES[tone] ?? TONES.neutral, className)}>{children}</span>
}

export function SeverityBadge({ severity }: { severity: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-surface-2 px-2 py-0.5 text-[11px] font-medium capitalize">
      <span className="h-2 w-2 rounded-full" style={{ background: SEVERITY_COLOR[severity] ?? 'var(--es-text-2)' }} aria-hidden />
      {severity}
    </span>
  )
}

const STATUS_TONE: Record<string, string> = {
  ready: 'success', succeeded: 'success', resolved: 'success', closed: 'neutral', active: 'success', up: 'success', confirmed: 'critical',
  processing: 'info', running: 'info', queued: 'neutral', in_progress: 'info', investigating: 'info', acknowledged: 'warning', staged: 'warning',
  waiting: 'warning', degraded: 'warning', open: 'warning', new: 'warning',
  failed: 'critical', cancelled: 'neutral', down: 'critical', archived: 'neutral', dismissed: 'neutral', not_installed: 'neutral',
}
export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={STATUS_TONE[status] ?? 'neutral'} className="capitalize">{status.replace(/_/g, ' ')}</Badge>
}

export function EngineBadge({ engine }: { engine: 'hadoop' | 'local' | string }) {
  return engine === 'hadoop'
    ? <Badge tone="primary" className="font-mono">Hadoop · YARN</Badge>
    : <Badge tone="warning" className="font-mono" >Local runner · not distributed</Badge>
}

// ------------------------------------------------------------------ Form fields
export function Field({ label, error, hint, children, htmlFor, required }: { label: string; error?: string; hint?: string; children: ReactNode; htmlFor?: string; required?: boolean }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-xs font-medium text-fg-2">{label}{required && <span className="text-critical"> *</span>}</label>
      {children}
      {error ? <p role="alert" className="text-xs text-critical">{error}</p> : hint ? <p className="text-xs text-fg-2/80">{hint}</p> : null}
    </div>
  )
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(({ invalid, className, ...rest }, ref) => (
  <input ref={ref} aria-invalid={invalid || undefined} className={clsx('input', className)} {...rest} />
))
Input.displayName = 'Input'

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }>(({ invalid, className, children, ...rest }, ref) => (
  <select ref={ref} aria-invalid={invalid || undefined} className={clsx('input pr-8', className)} {...rest}>{children}</select>
))
Select.displayName = 'Select'

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement> & { invalid?: boolean }>(({ invalid, className, ...rest }, ref) => (
  <textarea ref={ref} aria-invalid={invalid || undefined} className={clsx('input min-h-[96px]', className)} {...rest} />
))
Textarea.displayName = 'Textarea'

export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <label className={clsx('inline-flex cursor-pointer items-center gap-2 text-sm', disabled && 'opacity-50')}>
      <button type="button" role="switch" aria-checked={checked} disabled={disabled} onClick={() => onChange(!checked)}
        className={clsx('relative h-5 w-9 shrink-0 rounded-full transition-colors', checked ? 'bg-primary' : 'bg-surface-2 border border-line')}>
        <span className={clsx('absolute left-0 top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform', checked ? 'translate-x-4' : 'translate-x-0.5')} />
      </button>
      <span>{label}</span>
    </label>
  )
}

// ------------------------------------------------------------------ States
export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx('skeleton', className)} aria-hidden />
}

export function LoadingBlock({ rows = 4, className }: { rows?: number; className?: string }) {
  return (
    <div className={clsx('space-y-3', className)} role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className={clsx('h-4', i % 3 === 2 ? 'w-2/3' : 'w-full')} />)}
    </div>
  )
}

export function EmptyState({ title, description, action, icon }: { title: string; description?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-10 text-center">
      <motion.div className="float-slow flex h-12 w-12 items-center justify-center rounded-full bg-gradient-to-br from-primary/20 to-sand/10 text-primary-2 ring-1 ring-primary/25" initial={{ scale: 0, rotate: -30 }} animate={{ scale: 1, rotate: 0 }} transition={{ type: 'spring', stiffness: 260, damping: 16 }}>{icon ?? <Database className="h-5 w-5" />}</motion.div>
      <div>
        <p className="text-sm font-medium">{title}</p>
        {description && <p className="mx-auto mt-1 max-w-sm text-xs text-fg-2">{description}</p>}
      </div>
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : 'Could not load data'
  return (
    <div role="alert" className="flex flex-col items-center gap-3 py-8 text-center">
      <AlertTriangle className="h-6 w-6 text-critical" />
      <p className="text-sm">{msg}</p>
      {onRetry && <Button variant="secondary" size="sm" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={onRetry}>Retry</Button>}
    </div>
  )
}

/** Wraps a query's loading / error / empty / data states consistently. */
export function QueryState<T>({ query, empty, children, rows }: { query: { isLoading: boolean; error: unknown; data: T | undefined; refetch: () => unknown }; empty?: (d: T) => ReactNode | false; children: (d: T) => ReactNode; rows?: number }) {
  if (query.isLoading) return <LoadingBlock rows={rows} />
  if (query.error) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  if (query.data === undefined) return null
  const e = empty?.(query.data)
  if (e) return <>{e}</>
  return <>{children(query.data)}</>
}

// ------------------------------------------------------------------ Source note
export function SourceNote({ source, extra }: { source?: ResultSource | null; extra?: string }) {
  if (!source) return extra ? <p className="mt-3 text-[11px] text-fg-2">{extra}</p> : null
  return (
    <p className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px] text-fg-2">
      <Info className="h-3 w-3" aria-hidden />
      Source: {source.job} · run <span className="font-mono">{source.job_id.slice(-6)}</span> · <EngineBadge engine={source.engine} />
      {extra && <span>· {extra}</span>}
    </p>
  )
}

// ------------------------------------------------------------------ Modal / confirm
export function Modal({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const id = useId()
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const prev = document.activeElement as HTMLElement | null
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    setTimeout(() => ref.current?.querySelector<HTMLElement>('input,select,textarea,button:not([data-close])')?.focus(), 30)
    return () => { document.removeEventListener('keydown', onKey); prev?.focus() }
  }, [open, onClose])
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.div ref={ref} role="dialog" aria-modal="true" aria-labelledby={id} onMouseDown={(e) => e.stopPropagation()}
            initial={{ y: 24, opacity: 0, scale: 0.92 }} animate={{ y: 0, opacity: 1, scale: 1 }} exit={{ y: 10, opacity: 0, scale: 0.96 }} transition={{ type: 'spring', stiffness: 320, damping: 26 }}
            className={clsx('card max-h-[90vh] w-full overflow-hidden flex flex-col', wide ? 'max-w-4xl' : 'max-w-lg')}>
            <header className="flex items-center justify-between border-b border-line px-5 py-3.5">
              <h2 id={id} className="text-sm font-semibold">{title}</h2>
              <button data-close aria-label="Close" onClick={onClose} className="rounded-md p-1 text-fg-2 hover:bg-surface-2"><X className="h-4 w-4" /></button>
            </header>
            <div className="overflow-y-auto p-5">{children}</div>
            {footer && <footer className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function ConfirmDialog({ open, title, message, confirmLabel = 'Confirm', danger, loading, onConfirm, onClose }: { open: boolean; title: string; message: ReactNode; confirmLabel?: string; danger?: boolean; loading?: boolean; onConfirm: () => void; onClose: () => void }) {
  return (
    <Modal open={open} onClose={onClose} title={title}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant={danger ? 'danger' : 'primary'} loading={loading} onClick={onConfirm}>{confirmLabel}</Button></>}>
      <div className="text-sm text-fg-2">{message}</div>
    </Modal>
  )
}

// ------------------------------------------------------------------ Table / pagination
export function Table({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={clsx('rows-in overflow-x-auto', className)}>
      <table className="w-full text-left text-sm [&_th]:whitespace-nowrap [&_th]:px-3 [&_th]:py-2.5 [&_th]:text-[11px] [&_th]:font-medium [&_th]:uppercase [&_th]:tracking-wide [&_th]:text-fg-2 [&_td]:px-3 [&_td]:py-2.5 [&_tbody_tr]:border-t [&_tbody_tr]:border-line [&_tbody_tr]:transition-colors [&_tbody_tr:hover]:bg-primary/5">
        {children}
      </table>
    </div>
  )
}

export function Pagination({ page, pageSize, total, onChange }: { page: number; pageSize: number; total: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="mt-4 flex items-center justify-between text-xs text-fg-2">
      <span>{total === 0 ? 'No results' : `${(page - 1) * pageSize + 1}–${Math.min(total, page * pageSize)} of ${total.toLocaleString()}`}</span>
      <div className="flex items-center gap-1">
        <Button variant="ghost" size="sm" aria-label="Previous page" disabled={page <= 1} onClick={() => onChange(page - 1)}><ChevronLeft className="h-4 w-4" /></Button>
        <span className="px-2">Page {page} / {pages}</span>
        <Button variant="ghost" size="sm" aria-label="Next page" disabled={page >= pages} onClick={() => onChange(page + 1)}><ChevronRight className="h-4 w-4" /></Button>
      </div>
    </div>
  )
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div role="tablist" className="mb-5 inline-flex rounded-[10px] border border-line bg-surface p-1">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={clsx('relative rounded-lg px-3.5 py-1.5 text-sm transition-colors', value === t.id ? 'text-fg' : 'text-fg-2 hover:text-fg')}>
          {value === t.id && <motion.span layoutId={`tab-${tabs.map((x) => x.id).join('')}`} className="absolute inset-0 rounded-lg bg-surface-2 shadow-[inset_0_-2px_0_var(--es-primary)]" transition={{ type: 'spring', stiffness: 420, damping: 32 }} />}
          <span className="relative">{t.label}</span>
        </button>
      ))}
    </div>
  )
}

export function ProgressBar({ value, tone = 'primary' }: { value: number; tone?: 'primary' | 'critical' }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}>
      <motion.div className={clsx('stripes h-full rounded-full', tone === 'primary' ? 'bg-gradient-to-r from-primary to-sun-2' : 'bg-critical')} initial={{ width: 0 }} animate={{ width: `${Math.max(0, Math.min(100, value))}%` }} transition={{ type: 'spring', stiffness: 90, damping: 20 }} />
    </div>
  )
}

/** Animates a number from its previous value to the new one. Renders exactly `format(value)` when settled. */
export function CountUp({ value, format = (n: number) => Math.round(n).toLocaleString(), duration = 1.1 }: { value: number | null | undefined; format?: (n: number) => string; duration?: number }) {
  const ref = useRef<HTMLSpanElement>(null)
  const prev = useRef(0)
  useEffect(() => {
    if (value == null || !ref.current) return
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (reduce) { ref.current.textContent = format(value); prev.current = value; return }
    const ctl = animate(prev.current, value, { duration, ease: [0.16, 1, 0.3, 1], onUpdate: (v) => { if (ref.current) ref.current.textContent = format(v) } })
    prev.current = value
    return () => ctl.stop()
  }, [value]) // eslint-disable-line react-hooks/exhaustive-deps
  return <span ref={ref}>{value == null ? '—' : format(prev.current)}</span>
}

export function Kpi({ label, value, sub, icon, tone = 'primary', loading, index = 0 }: { label: string; value: ReactNode; sub?: ReactNode; icon: ReactNode; tone?: 'primary' | 'warning' | 'critical' | 'info'; loading?: boolean; index?: number }) {
  const color = { primary: 'text-primary-2 bg-gradient-to-br from-primary/25 to-sun-2/10 ring-1 ring-primary/25', warning: 'text-warning bg-warning/12', critical: 'text-critical bg-critical/12', info: 'text-info bg-info/12' }[tone]
  const bar = { primary: 'from-primary', warning: 'from-warning', critical: 'from-critical', info: 'from-info' }[tone]
  return (
    <motion.div className="card card-lift sheen group relative @container overflow-hidden p-4" initial={{ opacity: 0, y: 26, scale: 0.9 }} animate={{ opacity: 1, y: 0, scale: 1 }}
      whileHover={{ y: -3 }} transition={{ type: 'spring', stiffness: 260, damping: 18, delay: index * 0.07 }}>
      <span className={clsx('pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r to-transparent opacity-60 transition-opacity group-hover:opacity-100', bar)} aria-hidden />
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium text-fg-2">{label}</p>
          {loading ? <Skeleton className="mt-2 h-7 w-24" /> : <motion.p className="mt-1.5 break-words text-xl leading-tight font-semibold tracking-tight @[13rem]:text-2xl" initial={{ opacity: 0, filter: 'blur(6px)' }} animate={{ opacity: 1, filter: 'blur(0px)' }} transition={{ duration: 0.6, delay: 0.2 + index * 0.07 }}>{typeof value === 'number' ? <CountUp value={value} /> : value}</motion.p>}
        </div>
        <motion.span className={clsx('flex h-9 w-9 shrink-0 items-center justify-center rounded-lg transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-6', color)} initial={{ scale: 0, rotate: -45 }} animate={{ scale: 1, rotate: 0 }} transition={{ type: 'spring', stiffness: 300, damping: 14, delay: 0.15 + index * 0.07 }}>{icon}</motion.span>
      </div>
      {sub && <div className="mt-2 text-[11px] text-fg-2">{sub}</div>}
    </motion.div>
  )
}
