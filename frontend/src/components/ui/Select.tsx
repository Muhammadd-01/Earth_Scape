import { Children, forwardRef, isValidElement, useCallback, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState,
  type ReactElement, type ReactNode, type SelectHTMLAttributes } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'framer-motion'
import clsx from 'clsx'
import { Check, ChevronDown, X } from 'lucide-react'

type Opt = { value: string; label: ReactNode; text: string; disabled?: boolean }

function textOf(n: ReactNode): string {
  if (n == null || typeof n === 'boolean') return ''
  if (typeof n === 'string' || typeof n === 'number') return String(n)
  if (Array.isArray(n)) return n.map(textOf).join('')
  if (isValidElement(n)) return textOf((n.props as { children?: ReactNode }).children)
  return ''
}

function readOptions(children: ReactNode): Opt[] {
  const out: Opt[] = []
  Children.toArray(children).forEach((c) => {
    if (!isValidElement(c)) return
    const el = c as ReactElement<{ value?: string | number; children?: ReactNode; disabled?: boolean }>
    if (el.type === 'option') {
      const text = textOf(el.props.children)
      out.push({ value: el.props.value !== undefined ? String(el.props.value) : text, label: el.props.children, text, disabled: el.props.disabled })
    } else if (el.props.children) out.push(...readOptions(el.props.children))
  })
  return out
}

/**
 * Rounded, animated dropdown that keeps a real (visually hidden) <select> underneath. Works both controlled
 * (value/onChange) and uncontrolled with react-hook-form's register(): the hidden select holds the value and
 * receives the change event. The list renders in a portal so cards with overflow:hidden never clip it.
 */
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }>(
  ({ invalid, className, children, id, onChange, disabled, value, defaultValue, multiple, ...rest }, ref) => {
    const native = useRef<HTMLSelectElement>(null)
    useImperativeHandle(ref, () => native.current as HTMLSelectElement)
    const autoId = useId()
    const btnId = id ?? `sel-${autoId}`
    const listId = `${btnId}-list`
    const btn = useRef<HTMLButtonElement>(null)
    const list = useRef<HTMLUListElement>(null)
    const opts = readOptions(children)
    const [cur, setCur] = useState<string>(value != null ? String(value) : defaultValue != null ? String(defaultValue) : '')
    const [open, setOpen] = useState(false)
    const [active, setActive] = useState(0)
    const [pos, setPos] = useState<{ left: number; top: number; width: number; up: boolean }>({ left: 0, top: 0, width: 0, up: false })

    // Stay in sync with the hidden select (react-hook-form reset/setValue write to it directly).
    useLayoutEffect(() => {
      const v = value != null ? String(value) : native.current?.value ?? ''
      if (v !== cur) setCur(v)
    })

    const place = useCallback(() => {
      const r = btn.current?.getBoundingClientRect()
      if (!r) return
      const below = window.innerHeight - r.bottom
      const up = below < 260 && r.top > below
      setPos({ left: r.left, top: up ? r.top - 6 : r.bottom + 6, width: r.width, up })
    }, [])

    const openList = () => {
      if (disabled) return
      place()
      setActive(Math.max(0, opts.findIndex((o) => o.value === cur)))
      setOpen(true)
    }
    const choose = (o: Opt) => {
      if (o.disabled) return
      const el = native.current
      if (el) {
        el.value = o.value
        onChange?.({ target: el, currentTarget: el, type: 'change', nativeEvent: new Event('change') } as unknown as React.ChangeEvent<HTMLSelectElement>)
      }
      setCur(o.value)
      setOpen(false)
      btn.current?.focus()
    }

    useEffect(() => {
      if (!open) return
      const close = (e: Event) => {
        const t = e.target as Node
        if (list.current?.contains(t) || btn.current?.contains(t)) return
        setOpen(false)
      }
      const onScroll = (e: Event) => { if (!list.current?.contains(e.target as Node)) setOpen(false) }
      document.addEventListener('mousedown', close)
      window.addEventListener('resize', place)
      window.addEventListener('scroll', onScroll, true)
      return () => { document.removeEventListener('mousedown', close); window.removeEventListener('resize', place); window.removeEventListener('scroll', onScroll, true) }
    }, [open, place])

    useEffect(() => { if (open) list.current?.querySelector<HTMLElement>(`[data-i="${active}"]`)?.scrollIntoView({ block: 'nearest' }) }, [open, active])

    const onKey = (e: React.KeyboardEvent) => {
      if (!open && ['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) { e.preventDefault(); openList(); return }
      if (!open) return
      if (e.key === 'Escape') { e.preventDefault(); setOpen(false) }
      else if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(opts.length - 1, a + 1)) }
      else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(0, a - 1)) }
      else if (e.key === 'Home') { e.preventDefault(); setActive(0) }
      else if (e.key === 'End') { e.preventDefault(); setActive(opts.length - 1) }
      else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (opts[active]) choose(opts[active]) }
      else if (e.key === 'Tab') setOpen(false)
      else if (e.key.length === 1) {
        const i = opts.findIndex((o) => o.text.toLowerCase().startsWith(e.key.toLowerCase()))
        if (i >= 0) setActive(i)
      }
    }

    if (multiple) {
      return <select ref={native} id={id} multiple disabled={disabled} value={value} defaultValue={defaultValue} onChange={onChange}
        aria-invalid={invalid || undefined} className={clsx('input', className)} {...rest}>{children}</select>
    }

    const selected = opts.find((o) => o.value === cur)
    return (
      <div className={clsx('relative', className?.includes('w-auto') ? 'inline-block' : 'block w-full')}>
        <select ref={native} tabIndex={-1} aria-hidden value={value} defaultValue={value === undefined ? defaultValue : undefined}
          onChange={(e) => { setCur(e.target.value); onChange?.(e) }} disabled={disabled} className="sr-only" {...rest}>{children}</select>
        <button ref={btn} type="button" id={btnId} role="combobox" aria-haspopup="listbox" aria-expanded={open} aria-controls={listId}
          aria-label={rest['aria-label']} aria-invalid={invalid || undefined} disabled={disabled}
          onClick={() => (open ? setOpen(false) : openList())} onKeyDown={onKey}
          className={clsx('input group flex items-center justify-between gap-2 text-left disabled:cursor-not-allowed disabled:opacity-60', open && 'border-primary!', className)}>
          <span className={clsx('truncate', !selected && 'text-fg-2')}>{selected?.label ?? 'Select…'}</span>
          <ChevronDown className={clsx('h-4 w-4 shrink-0 text-fg-2 transition-transform duration-300', open && 'rotate-180 text-primary-2')} aria-hidden />
        </button>
        {createPortal(
          <AnimatePresence>
            {open && (
              <motion.ul ref={list} id={listId} role="listbox" aria-labelledby={btnId}
                initial={{ opacity: 0, y: pos.up ? 8 : -8, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: pos.up ? 6 : -6, scale: 0.97 }}
                transition={{ type: 'spring', stiffness: 420, damping: 30 }}
                style={{ position: 'fixed', left: pos.left, top: pos.top, minWidth: Math.max(pos.width, 160), transformOrigin: pos.up ? 'bottom' : 'top', translate: pos.up ? '0 -100%' : undefined }}
                className="card z-[80] max-h-64 overflow-y-auto rounded-2xl! p-1.5 shadow-2xl">
                {opts.map((o, i) => (
                  <li key={o.value + i} data-i={i} role="option" aria-selected={o.value === cur} aria-disabled={o.disabled || undefined}
                    onMouseEnter={() => setActive(i)} onMouseDown={(e) => e.preventDefault()} onClick={() => choose(o)}
                    className={clsx('flex cursor-pointer items-center justify-between gap-3 rounded-xl px-3 py-2 text-sm transition-colors',
                      i === active && 'bg-primary/12 text-fg', o.value === cur && 'font-medium text-primary-2', o.disabled && 'cursor-not-allowed opacity-50')}>
                    <span className="truncate">{o.label}</span>
                    {o.value === cur && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }}><Check className="h-3.5 w-3.5" /></motion.span>}
                  </li>
                ))}
                {opts.length === 0 && <li className="px-3 py-2 text-xs text-fg-2">No options</li>}
              </motion.ul>
            )}
          </AnimatePresence>, document.body)}
      </div>
    )
  })
Select.displayName = 'Select'

/** Rounded multi-select dropdown with tick boxes and removable chips (replaces the native multi-select). */
export function MultiSelect({ id, options, value, onChange, placeholder = 'Select…', label }: {
  id?: string; options: { value: string; label: string }[]; value: string[]; onChange: (v: string[]) => void; placeholder?: string; label?: string
}) {
  const autoId = useId()
  const btnId = id ?? `ms-${autoId}`
  const btn = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [filter, setFilter] = useState('')
  const [pos, setPos] = useState({ left: 0, top: 0, width: 0 })
  const place = useCallback(() => {
    const r = btn.current?.getBoundingClientRect()
    if (r) setPos({ left: r.left, top: r.bottom + 6, width: r.width })
  }, [])
  useEffect(() => {
    if (!open) return
    const close = (e: Event) => { const t = e.target as Node; if (!list.current?.contains(t) && !btn.current?.contains(t)) setOpen(false) }
    const onScroll = (e: Event) => { if (!list.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', close)
    window.addEventListener('resize', place)
    window.addEventListener('scroll', onScroll, true)
    return () => { document.removeEventListener('mousedown', close); window.removeEventListener('resize', place); window.removeEventListener('scroll', onScroll, true) }
  }, [open, place])
  const toggle = (v: string) => onChange(value.includes(v) ? value.filter((x) => x !== v) : [...value, v])
  const shown = options.filter((o) => o.label.toLowerCase().includes(filter.toLowerCase()))
  const chosen = options.filter((o) => value.includes(o.value))
  return (
    <div className="relative">
      <div ref={btn} id={btnId} role="combobox" tabIndex={0} aria-haspopup="listbox" aria-expanded={open} aria-label={label}
        onClick={() => { place(); setOpen((o) => !o) }}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown') { e.preventDefault(); place(); setOpen(true) } else if (e.key === 'Escape') setOpen(false) }}
        className={clsx('input flex min-h-10 cursor-pointer flex-wrap items-center gap-1.5 py-1.5 pr-9', open && 'border-primary!')}>
        {chosen.length === 0 && <span className="text-fg-2">{placeholder}</span>}
        <AnimatePresence initial={false}>
          {chosen.map((o) => (
            <motion.span key={o.value} layout initial={{ opacity: 0, scale: 0.7 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.7 }}
              className="inline-flex items-center gap-1 rounded-full bg-primary/15 py-0.5 pl-2.5 pr-1 text-xs text-fg ring-1 ring-primary/30">
              {o.label}
              <button type="button" aria-label={`Remove ${o.label}`} onClick={(e) => { e.stopPropagation(); toggle(o.value) }}
                className="rounded-full p-0.5 text-fg-2 transition hover:rotate-90 hover:bg-primary/25 hover:text-fg"><X className="h-3 w-3" /></button>
            </motion.span>
          ))}
        </AnimatePresence>
        <ChevronDown className={clsx('pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-2 transition-transform duration-300', open && 'rotate-180 text-primary-2')} aria-hidden />
      </div>
      {createPortal(
        <AnimatePresence>
          {open && (
            <motion.div ref={list} initial={{ opacity: 0, y: -8, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -6, scale: 0.97 }}
              transition={{ type: 'spring', stiffness: 420, damping: 30 }} style={{ position: 'fixed', left: pos.left, top: pos.top, width: Math.max(pos.width, 240), transformOrigin: 'top' }}
              className="card z-[80] rounded-2xl! p-1.5 shadow-2xl">
              <input autoFocus value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter…" aria-label="Filter options"
                className="input mb-1.5 h-8 rounded-xl! text-xs" />
              <div role="listbox" aria-multiselectable="true" className="max-h-60 overflow-y-auto">
                {shown.map((o) => {
                  const on = value.includes(o.value)
                  return (
                    <div key={o.value} role="option" aria-selected={on} tabIndex={0} onClick={() => toggle(o.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(o.value) } }}
                      className={clsx('flex cursor-pointer items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm transition-colors hover:bg-primary/12', on && 'text-primary-2')}>
                      <span className={clsx('flex h-4 w-4 shrink-0 items-center justify-center rounded-md border transition', on ? 'border-primary bg-primary text-on-primary' : 'border-line')}>
                        {on && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }}><Check className="h-3 w-3" /></motion.span>}
                      </span>
                      <span className="truncate">{o.label}</span>
                    </div>
                  )
                })}
                {shown.length === 0 && <p className="px-3 py-2 text-xs text-fg-2">No matches</p>}
              </div>
              {value.length > 0 && <button type="button" onClick={() => onChange([])} className="mt-1 w-full rounded-xl px-2.5 py-1.5 text-left text-xs text-fg-2 hover:bg-surface-2 hover:text-fg">Reset to default</button>}
            </motion.div>
          )}
        </AnimatePresence>, document.body)}
    </div>
  )
}
