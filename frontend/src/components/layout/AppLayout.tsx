import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AnimatePresence, motion, useScroll, useSpring } from 'framer-motion'
import clsx from 'clsx'
import { Bell, CheckCheck, ChevronRight, LogOut, Menu, Moon, PanelLeftClose, PanelLeftOpen, Search, Sun, UserCircle2, WifiOff, X } from 'lucide-react'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { fmtRelative, SEVERITY_COLOR } from '../../lib/format'
import { useTheme } from '../../lib/theme'
import type { Notification } from '../../lib/types'
import { useWs } from '../../lib/ws'
import { NAV } from './nav'
import { Logo } from '../brand/Logo'
import { MaintenanceBanner } from '../compliance'
import { useIdleLogout } from '../../lib/idle'

function HomeLogo({ collapsed }: { collapsed: boolean }) {
  return <Link to="/" className="group px-1" aria-label="EarthScape home"><Logo collapsed={collapsed} /></Link>
}

function Sidebar({ collapsed, mobileOpen, onClose }: { collapsed: boolean; mobileOpen: boolean; onClose: () => void }) {
  const { can } = useAuth()
  const items = NAV.filter((n) => can(n.permission))
  const groups = [...new Set(items.map((i) => i.group))]
  const content = (
    <nav className="flex h-full flex-col gap-4 overflow-y-auto px-3 py-4" aria-label="Main navigation">
      <div className="flex items-center justify-between"><HomeLogo collapsed={collapsed} />
        <button className="rounded-md p-1 text-fg-2 lg:hidden" aria-label="Close menu" onClick={onClose}><X className="h-4 w-4" /></button>
      </div>
      {groups.map((g, gi) => (
        <motion.div key={g} initial={{ opacity: 0, x: -14 }} animate={{ opacity: 1, x: 0 }} transition={{ type: 'spring', stiffness: 220, damping: 24, delay: 0.05 + gi * 0.07 }}>
          {!collapsed && <p className="mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-fg-2/70">{g}</p>}
          <ul className="space-y-0.5">
            {items.filter((i) => i.group === g).map((i) => (
              <li key={i.path}>
                <NavLink to={i.path} end={i.path === '/'} onClick={onClose} title={collapsed ? i.label : undefined}
                  className={({ isActive }) => clsx('group relative flex items-center gap-3 rounded-xl px-2.5 py-2 text-sm transition-[color,background-color,transform] duration-200',
                    isActive ? 'bg-gradient-to-r from-primary/20 via-sand/6 to-transparent text-fg shadow-[inset_0_0_0_1px_color-mix(in_srgb,var(--es-primary)_24%,transparent)]' : 'text-fg-2 hover:translate-x-0.5 hover:bg-surface-2/70 hover:text-fg', collapsed && 'justify-center')}>
                  {({ isActive }) => (<>
                    {isActive && <motion.span layoutId="nav-active" transition={{ type: 'spring', stiffness: 420, damping: 34 }} className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-primary shadow-[0_0_12px_var(--es-primary)]" />}
                    <i.icon className={clsx('nav-icon h-4 w-4 shrink-0', isActive && 'text-primary-2')} aria-hidden />
                    {!collapsed && <span className="truncate">{i.label}</span>}
                  </>)}
                </NavLink>
              </li>
            ))}
          </ul>
        </motion.div>
      ))}
      {!collapsed && <p className="mt-auto px-2 text-[10px] leading-relaxed text-fg-2/70">Understanding Climate.<br />Predicting Tomorrow.</p>}
    </nav>
  )
  return (
    <>
      <motion.aside initial={{ x: -40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 180, damping: 24 }}
        className={clsx('glass shell-float hidden shrink-0 overflow-hidden transition-[width] duration-300 lg:block', collapsed ? 'w-[76px]' : 'w-64')}>{content}</motion.aside>
      <AnimatePresence>
        {mobileOpen && (
          <motion.div className="fixed inset-0 z-40 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/50" onClick={onClose} />
            <motion.aside className="shell-float absolute inset-y-2 left-2 w-72 overflow-hidden bg-bg-2" initial={{ x: -300 }} animate={{ x: 0 }} exit={{ x: -300 }} transition={{ type: 'spring', stiffness: 260, damping: 30 }}>{content}</motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}

function useClickOutside(ref: React.RefObject<HTMLElement | null>, fn: () => void) {
  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) fn() }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [ref, fn])
}

function GlobalSearch() {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const nav = useNavigate()
  const ref = useRef<HTMLDivElement>(null)
  useClickOutside(ref, () => setOpen(false))
  const [debounced, setDebounced] = useState('')
  useEffect(() => { const t = setTimeout(() => setDebounced(q.trim()), 250); return () => clearTimeout(t) }, [q])
  const res = useQuery({ queryKey: ['search', debounced], queryFn: () => api.get<{ type: string; title: string; url: string }[]>('/analytics/search', { q: debounced }), enabled: debounced.length >= 2 })
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key === 'k') { e.preventDefault(); ref.current?.querySelector('input')?.focus() } }
    document.addEventListener('keydown', k)
    return () => document.removeEventListener('keydown', k)
  }, [])
  return (
    <div ref={ref} className="relative w-full max-w-md">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-2" aria-hidden />
      <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true) }} onFocus={() => setOpen(true)} placeholder="Search datasets, stations, reports…  (Ctrl K)"
        aria-label="Global search" className="input h-9 rounded-full! pl-9!" />
      {open && debounced.length >= 2 && (
        <div className="card absolute left-0 right-0 top-11 z-30 max-h-80 overflow-y-auto p-1.5" role="listbox">
          {res.isLoading && <p className="p-3 text-xs text-fg-2">Searching…</p>}
          {res.data?.length === 0 && <p className="p-3 text-xs text-fg-2">No matches for “{debounced}”</p>}
          {res.data?.map((r, i) => (
            <button key={i} role="option" onClick={() => { nav(r.url); setOpen(false); setQ('') }} className="flex w-full items-center justify-between gap-3 rounded-md px-3 py-2 text-left text-sm hover:bg-surface-2">
              <span className="truncate">{r.title}</span><span className="shrink-0 text-[10px] uppercase tracking-wide text-fg-2">{r.type}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function NotificationCenter() {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useClickOutside(ref, () => setOpen(false))
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['notifications'], queryFn: () => api.get<{ items: Notification[]; unread: number }>('/notifications', { limit: 20 }), refetchInterval: 60000 })
  const readAll = useMutation({ mutationFn: () => api.post('/notifications/read-all'), onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }) })
  const readOne = useMutation({ mutationFn: (id: string) => api.post(`/notifications/${id}/read`), onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }) })
  const unread = q.data?.unread ?? 0
  return (
    <div ref={ref} className="relative">
      <button aria-label={`Notifications, ${unread} unread`} onClick={() => setOpen((o) => !o)} className="relative rounded-full p-2 text-fg-2 transition hover:bg-surface-2 hover:text-fg">
        <Bell className="h-[18px] w-[18px]" />
        {unread > 0 && <motion.span key={unread} initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 500, damping: 14 }} className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-critical px-1 text-[9px] font-bold text-white">{unread > 99 ? '99+' : unread}</motion.span>}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -8, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -6, scale: 0.97 }} transition={{ type: 'spring', stiffness: 380, damping: 26 }} style={{ transformOrigin: 'top right' }} className="card absolute right-0 top-11 z-30 w-[22rem] overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
              <p className="text-sm font-semibold">Notifications</p>
              <button disabled={!unread} onClick={() => readAll.mutate()} className="flex items-center gap-1 text-xs text-primary-2 disabled:opacity-40"><CheckCheck className="h-3.5 w-3.5" />Mark all read</button>
            </div>
            <ul className="max-h-96 overflow-y-auto">
              {q.data?.items.length === 0 && <li className="p-6 text-center text-xs text-fg-2">You're all caught up.</li>}
              {q.data?.items.map((n) => (
                <li key={n.id}>
                  <button onClick={() => !n.read && readOne.mutate(n.id)} className={clsx('flex w-full gap-3 border-b border-line px-4 py-3 text-left hover:bg-surface-2', !n.read && 'bg-primary/5')}>
                    <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full" style={{ background: n.read ? 'transparent' : SEVERITY_COLOR[n.severity] }} />
                    <span className="min-w-0">
                      <span className="block truncate text-sm">{n.title}</span>
                      <span className="mt-0.5 line-clamp-2 block text-xs text-fg-2">{n.message}</span>
                      <span className="mt-1 block text-[10px] text-fg-2/80">{fmtRelative(n.created_at)} · {n.category}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            <Link to="/alerts" onClick={() => setOpen(false)} className="block py-2.5 text-center text-xs text-primary-2 hover:bg-surface-2">Open alerts centre</Link>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function UserMenu() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useClickOutside(ref, () => setOpen(false))
  const nav = useNavigate()
  if (!user) return null
  const initials = user.full_name.split(' ').map((s) => s[0]).slice(0, 2).join('').toUpperCase()
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen((o) => !o)} aria-label="User menu" aria-expanded={open} className="flex items-center gap-2 rounded-full p-1 pr-3 transition hover:bg-surface-2">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-primary/40 via-sand/20 to-info/30 text-xs font-semibold text-fg ring-1 ring-primary/50">{initials}</span>
        <span className="hidden text-left leading-tight md:block">
          <span className="block max-w-[140px] truncate text-sm">{user.full_name}</span>
          <span className="block text-[10px] uppercase tracking-wide text-fg-2">{user.role}</span>
        </span>
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -8, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -6, scale: 0.97 }} transition={{ type: 'spring', stiffness: 380, damping: 26 }} style={{ transformOrigin: 'top right' }} className="card absolute right-0 top-12 z-30 w-56 p-1.5">
            <p className="truncate px-3 py-2 text-xs text-fg-2">{user.email}</p>
            <button onClick={() => { nav('/settings'); setOpen(false) }} className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-surface-2"><UserCircle2 className="h-4 w-4" />Profile & settings</button>
            <button onClick={async () => { await logout(); nav('/login') }} className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm text-critical hover:bg-surface-2"><LogOut className="h-4 w-4" />Sign out</button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function Breadcrumbs() {
  const { pathname } = useLocation()
  const item = useMemo(() => NAV.find((n) => (n.path === '/' ? pathname === '/' : pathname.startsWith(n.path))), [pathname])
  return (
    <nav aria-label="Breadcrumb" className="mb-4 flex items-center gap-1.5 text-xs text-fg-2">
      <Link to="/" className="hover:text-fg">EarthScape</Link>
      {item && <><ChevronRight className="h-3 w-3" />{item.group}<ChevronRight className="h-3 w-3" /><span className="text-fg">{item.label}</span></>}
    </nav>
  )
}

export default function AppLayout() {
  const { user, setUser } = useAuth()
  const { theme, toggle } = useTheme()
  const { status } = useWs()
  useIdleLogout()
  const mainRef = useRef<HTMLElement>(null)
  const pageRef = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ container: mainRef })
  const progress = useSpring(scrollYProgress, { stiffness: 200, damping: 30, restDelta: 0.001 })
  const [collapsed, setCollapsed] = useState(!!user?.preferences?.sidebar_collapsed)
  const [mobileOpen, setMobileOpen] = useState(false)
  const { pathname } = useLocation()
  const toggleCollapsed = () => {
    const next = !collapsed
    setCollapsed(next)
    api.patch<any>('/auth/me', { preferences: { sidebar_collapsed: next } }).then(setUser).catch(() => undefined)
  }
  return (
    <div className="flex h-full gap-3 p-2 lg:p-3">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-primary focus:px-3 focus:py-1.5 focus:text-on-primary">Skip to content</a>
      <Sidebar collapsed={collapsed} mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <motion.header initial={{ y: -56, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 200, damping: 26 }} className="glass shell-float relative z-20 flex h-14 shrink-0 items-center gap-3 px-3 sm:px-4">
          <span className="pointer-events-none absolute inset-x-8 bottom-[-1px] h-px bg-gradient-to-r from-transparent via-primary/60 to-transparent" aria-hidden />
          <button className="rounded-full p-2 text-fg-2 transition hover:bg-surface-2 lg:hidden" aria-label="Open menu" onClick={() => setMobileOpen(true)}><Menu className="h-5 w-5" /></button>
          <button className="hidden rounded-full p-2 text-fg-2 transition hover:bg-surface-2 lg:block" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={toggleCollapsed}>
            {collapsed ? <PanelLeftOpen className="h-[18px] w-[18px]" /> : <PanelLeftClose className="h-[18px] w-[18px]" />}
          </button>
          <GlobalSearch />
          <div className="ml-auto flex items-center gap-1">
            <span className={clsx('mr-1 hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] sm:flex', status === 'open' ? 'bg-success/12 text-success' : 'bg-warning/12 text-warning')} title="Real-time connection">
              {status === 'open' ? <span className="live-dot h-1.5 w-1.5 rounded-full bg-success" aria-hidden /> : <WifiOff className="h-3 w-3" />}{status === 'open' ? 'Live' : status === 'connecting' ? 'Connecting' : 'Offline'}
            </span>
            <button onClick={toggle} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`} className="rounded-full p-2 text-fg-2 hover:bg-surface-2 hover:text-fg">
              <AnimatePresence mode="wait" initial={false}><motion.span key={theme} className="block" initial={{ rotate: -90, scale: 0 }} animate={{ rotate: 0, scale: 1 }} exit={{ rotate: 90, scale: 0 }} transition={{ duration: 0.25 }}>{theme === 'dark' ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}</motion.span></AnimatePresence>
            </button>
            <NotificationCenter />
            <UserMenu />
          </div>
        </motion.header>
        <MaintenanceBanner />
        <main id="main" ref={mainRef} className="relative flex-1 overflow-y-auto rounded-[28px]">
          <motion.div aria-hidden style={{ scaleX: progress }} className="sticky top-0 z-10 h-[3px] origin-left rounded-full bg-gradient-to-r from-ocean-2 via-primary to-sun-2 shadow-[0_0_10px_var(--es-primary)]" />
          <motion.div key={pathname} initial={{ opacity: 0, y: 22, scale: 0.985, filter: 'blur(6px)' }} animate={{ opacity: 1, y: 0, scale: 1, filter: 'blur(0px)' }}
            transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }} ref={pageRef} onAnimationComplete={() => { if (pageRef.current) pageRef.current.style.filter = 'none' }}
            className="mx-auto -mt-[3px] w-full max-w-[1500px] px-1 pb-5 pt-2 sm:px-3 lg:px-5">
            <Breadcrumbs />
            <Outlet />
          </motion.div>
        </main>
      </div>
    </div>
  )
}
