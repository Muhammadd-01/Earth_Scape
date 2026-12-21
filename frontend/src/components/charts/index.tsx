import { Select } from '../ui/Select'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ResponsiveContainer, Tooltip } from 'recharts'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../lib/api'
import type { Station } from '../../lib/types'

/** Shared axis/grid styling so every chart follows the theme tokens. */
export const axisProps = { stroke: 'var(--es-text-2)', fontSize: 11, tickLine: false, axisLine: false } as const
export const gridProps = { stroke: 'var(--es-chart-grid)', strokeDasharray: '3 3', vertical: false } as const

export function ChartTooltip(props: { formatter?: (v: number | string, name: string) => [ReactNode, ReactNode] | ReactNode; labelFormatter?: (l: any) => ReactNode }) {
  return (
    <Tooltip
      cursor={{ stroke: 'var(--es-primary)', strokeOpacity: 0.45, strokeDasharray: '3 3' }}
      contentStyle={{ background: 'color-mix(in srgb, var(--es-surface) 92%, transparent)', backdropFilter: 'blur(8px)', border: '1px solid color-mix(in srgb, var(--es-primary) 35%, var(--es-border))', borderRadius: 10, fontSize: 12, color: 'var(--es-text)', boxShadow: 'var(--es-shadow)' }}
      labelStyle={{ color: 'var(--es-text-2)', marginBottom: 4 }}
      itemStyle={{ padding: 0 }}
      formatter={props.formatter as any}
      labelFormatter={props.labelFormatter}
    />
  )
}

/** Mounts its chart only once scrolled into view, so Recharts' draw-in animation plays where the user can see it,
 *  and reveals it with a left-to-right wipe. */
export function ChartBox({ height = 280, children }: { height?: number; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const [seen, setSeen] = useState(() => typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    if (seen || !ref.current) return
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect() } }, { rootMargin: '0px 0px -40px 0px' })
    io.observe(ref.current)
    return () => io.disconnect()
  }, [seen])
  return (
    <div ref={ref} style={{ height }} className="w-full">
      {seen ? <div className="chart-reveal h-full w-full"><ResponsiveContainer width="100%" height="100%">{children as any}</ResponsiveContainer></div>
        : <div className="skeleton h-full w-full opacity-40" aria-hidden />}
    </div>
  )
}

export function useStations() {
  return useQuery({ queryKey: ['stations'], queryFn: () => api.get<Station[]>('/storage/stations'), staleTime: 5 * 60_000 })
}

export function StationSelect({ value, onChange, allowAll = true, className, id }: { value: string; onChange: (v: string) => void; allowAll?: boolean; className?: string; id?: string }) {
  const stations = useStations()
  return (
    <Select id={id} aria-label="Station" value={value} onChange={(e) => onChange(e.target.value)} className={`h-9 w-auto min-w-[220px] ${className ?? ''}`}>
      {allowAll && <option value="">All stations</option>}
      {(stations.data ?? []).filter((s) => !s.simulated).map((s) => <option key={s.station_id} value={s.station_id}>{s.station_name} · {s.country}</option>)}
    </Select>
  )
}
