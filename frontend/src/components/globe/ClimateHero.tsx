import { lazy, Suspense, useMemo } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowRight, MapPin, Sparkles, Thermometer, X } from 'lucide-react'
import { api } from '../../lib/api'
import { fmtCompact, fmtNum, tempColor } from '../../lib/format'
import { Button, CountUp, TypeText } from '../ui'
import type { GlobePoint } from './Globe'

const Globe = lazy(() => import('./Globe'))
const RANGE: [number, number] = [-5, 30]

interface GeoStation {
  station_id: string; station_name?: string; country?: string; region?: string; latitude: number; longitude: number
  value: number | null; days: number; first_date?: string; last_date?: string; simulated?: boolean
}

interface HeroStats { records?: number; anomalies?: number; models?: number }

const ease = [0.16, 1, 0.3, 1] as const
const item = { hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0, transition: { duration: 0.6, ease } } }

export default function ClimateHero({ station, onStation, stats }: { station: string; onStation: (id: string) => void; stats: HeroStats }) {
  const q = useQuery({ queryKey: ['globe-stations'], queryFn: () => api.get<{ stations: GeoStation[] }>('/analytics/geo', { metric: 'tavg_c' }), staleTime: 5 * 60_000 })
  const real = useMemo(() => (q.data?.stations ?? []).filter((s) => !s.simulated && Number.isFinite(s.latitude) && Number.isFinite(s.longitude)), [q.data])
  const points: GlobePoint[] = useMemo(() => real.map((s) => ({
    id: s.station_id, name: s.station_name ?? s.station_id, lat: s.latitude, lon: s.longitude, value: s.value,
    detail: `${s.country ?? ''}${s.value != null ? ` · ${s.value.toFixed(1)} °C mean` : ''}`,
  })), [real])
  const years = useMemo(() => {
    const ys = real.flatMap((s) => [s.first_date, s.last_date]).filter(Boolean).map((d) => new Date(d!).getUTCFullYear())
    return ys.length ? Math.max(...ys) - Math.min(...ys) + 1 : null
  }, [real])
  const sel = real.find((s) => s.station_id === station)

  return (
    <section className="card ring-sun relative mb-6 overflow-clip">
      {/* decorative orbit rings */}
      <svg className="pointer-events-none absolute -right-24 -top-24 h-[34rem] w-[34rem] opacity-40" viewBox="0 0 400 400" aria-hidden>
        <circle cx="200" cy="200" r="190" fill="none" stroke="var(--es-info)" strokeOpacity=".18" strokeDasharray="2 6" />
        <g className="origin-center animate-[spin_60s_linear_infinite]" style={{ transformBox: 'fill-box' }}>
          <circle cx="200" cy="200" r="150" fill="none" stroke="var(--es-primary)" strokeOpacity=".22" strokeDasharray="1 10" strokeWidth="2" />
          <circle cx="350" cy="200" r="4" fill="var(--es-primary)" opacity=".7" />
        </g>
        <circle cx="200" cy="200" r="110" fill="none" stroke="var(--es-sand)" strokeOpacity=".12" />
      </svg>
      <div className="relative grid items-center gap-6 p-6 lg:grid-cols-[1.05fr_1fr] lg:p-8">
        <motion.div variants={{ show: { transition: { staggerChildren: 0.08 } } }} initial="hidden" animate="show">
          <motion.span variants={item} className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-[11px] font-medium text-primary-2">
            <span className="live-dot h-1.5 w-1.5 rounded-full bg-primary-2" /> Climate Intelligence Platform
          </motion.span>
          <motion.h1 variants={item} className="mt-4 text-3xl font-semibold leading-[1.1] tracking-tight sm:text-4xl xl:text-[2.75rem]">
            <TypeText text="Understanding Climate." speed={45} caret={false} /><br /><span className="text-gradient"><TypeText text="Predicting Tomorrow." speed={45} delay={1100} /></span>
          </motion.h1>
          <motion.p variants={item} className="mt-3 max-w-lg text-sm leading-relaxed text-fg-2">
            Monitor · Analyze · Predict · Take action. Every figure here is computed from real NOAA GHCN-Daily and Our World in Data records processed on Hadoop.
          </motion.p>
          <motion.dl variants={item} className="mt-6 grid max-w-lg grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { k: 'Stations', v: real.length || null, f: (n: number) => fmtNum(Math.round(n)) },
              { k: 'Records', v: stats.records ?? null, f: (n: number) => fmtCompact(Math.round(n)) },
              { k: 'Years', v: years, f: (n: number) => fmtNum(Math.round(n)) },
              { k: 'Anomalies', v: stats.anomalies ?? null, f: (n: number) => fmtNum(Math.round(n)) },
            ].map((x) => (
              <motion.div key={x.k} whileHover={{ y: -3, scale: 1.03 }} transition={{ type: 'spring', stiffness: 400, damping: 18 }} className="rounded-xl border border-line bg-bg/40 px-3 py-2.5 transition-colors hover:border-primary/50 hover:shadow-[var(--es-glow)]">
                <dt className="text-[10px] font-medium uppercase tracking-[0.12em] text-fg-2">{x.k}</dt>
                <dd className="mt-0.5 text-xl font-semibold tracking-tight"><CountUp value={x.v} format={x.f} /></dd>
              </motion.div>
            ))}
          </motion.dl>
          <motion.div variants={item} className="mt-6 flex flex-wrap gap-2">
            <Link to="/explorer"><Button icon={<Sparkles className="h-4 w-4" />}>Explore data</Button></Link>
            <Link to="/predictions"><Button variant="secondary">View forecasts <ArrowRight className="h-4 w-4" /></Button></Link>
          </motion.div>
          <motion.div variants={item} className="mt-6 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10px] text-fg-2">
            <span className="whitespace-nowrap">{RANGE[0]} °C</span>
            <span className="h-1.5 w-36 rounded-full" style={{ background: `linear-gradient(90deg, ${[0, .2, .4, .6, .8, 1].map((t) => tempColor(RANGE[0] + t * (RANGE[1] - RANGE[0]), RANGE[0], RANGE[1])).join(',')})` }} />
            <span className="whitespace-nowrap">{RANGE[1]} °C</span>
            <span className="ml-1">Marker colour: mean of all observed days. Positions: real station coordinates. Day and night: the sun's position at the current time (UTC).</span>
          </motion.div>
        </motion.div>

        <motion.div className="relative mx-auto w-full max-w-[460px]" initial={{ opacity: 0, scale: 0.92 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.9, ease }}>
          <Suspense fallback={<div className="aspect-square w-full animate-pulse rounded-full bg-surface-2/60" />}>
            <Globe points={points} selectedId={station || null} onSelect={(id) => onStation(id ?? '')} colorRange={RANGE}
              label={`Interactive globe showing ${points.length} weather stations. Drag or use arrow keys to rotate, click a station to filter this page.`} />
          </Suspense>
          {!station && points.length > 0 && (
            <p className="pointer-events-none absolute bottom-2 left-2 rounded-full bg-bg-2/70 px-2.5 py-1 text-[10px] text-fg-2 backdrop-blur">Drag to rotate · click a station</p>
          )}
          <AnimatePresence>
            {sel && (
              <motion.div key={sel.station_id} initial={{ opacity: 0, y: 12, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8 }}
                transition={{ duration: 0.35, ease }} className="glass absolute bottom-2 left-2 w-60 rounded-xl border border-primary/30 p-3 shadow-xl">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{sel.station_name}</p>
                    <p className="flex items-center gap-1 text-[11px] text-fg-2"><MapPin className="h-3 w-3" />{sel.country} · {sel.latitude.toFixed(2)}°, {sel.longitude.toFixed(2)}°</p>
                  </div>
                  <button className="rounded p-0.5 text-fg-2 hover:text-fg" aria-label="Clear station filter" onClick={() => onStation('')}><X className="h-3.5 w-3.5" /></button>
                </div>
                <div className="mt-2 flex items-end gap-2">
                  <Thermometer className="mb-1 h-4 w-4" style={{ color: tempColor(sel.value, RANGE[0], RANGE[1]) }} />
                  <span className="text-2xl font-semibold tracking-tight">{sel.value != null ? <CountUp value={sel.value} format={(n) => n.toFixed(1)} /> : '—'}</span>
                  <span className="mb-1 text-xs text-fg-2">°C mean</span>
                </div>
                <p className="mt-1 text-[10px] text-fg-2">{fmtNum(sel.days)} observed days{sel.first_date && sel.last_date ? ` · ${sel.first_date.slice(0, 4)}–${sel.last_date.slice(0, 4)}` : ''}</p>
                <p className="mt-1.5 text-[10px] text-primary-2">Charts below are filtered to this station.</p>
              </motion.div>
            )}
          </AnimatePresence>
        </motion.div>
      </div>
    </section>
  )
}
