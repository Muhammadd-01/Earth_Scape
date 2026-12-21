import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CircleMarker, LayerGroup, LayersControl, MapContainer, Popup, TileLayer, Tooltip } from 'react-leaflet'
import { api } from '../lib/api'
import { fmtDate, fmtNum, SEVERITY_COLOR, tempColor } from '../lib/format'
import { useTheme } from '../lib/theme'
import { Card, ErrorState, Field, Input, LoadingBlock, PageHeader, Select, Table } from '../components/ui'

type Metric = 'tavg_c' | 'tmax_c' | 'tmin_c' | 'prcp_mm'
const METRIC_LABEL: Record<Metric, string> = { tavg_c: 'Mean temperature', tmax_c: 'Mean daily maximum', tmin_c: 'Mean daily minimum', prcp_mm: 'Mean annual precipitation' }

function precipColor(v: number | null, max: number) {
  if (v == null) return 'transparent'
  const t = Math.max(0, Math.min(1, v / max))
  const a = [230, 244, 239], b = [33, 102, 172]
  return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * t)).join(',')})`
}

export function ClimateMap({ height = 520, compact = false, metric = 'tavg_c', start, end, region }: { height?: number; compact?: boolean; metric?: Metric; start?: string; end?: string; region?: string }) {
  const { theme } = useTheme()
  const q = useQuery({ queryKey: ['geo', metric, start, end, region], queryFn: () => api.get<any>('/analytics/geo', { metric, start, end, region }) })
  const maxP = useMemo(() => Math.max(1, ...(q.data?.stations ?? []).map((s: any) => s.value ?? 0)), [q.data])
  if (q.isLoading) return <LoadingBlock rows={6} />
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  // Standard OpenStreetMap tiles (no API key); the dark theme inverts them with a CSS filter.
  const tiles = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
  const color = (v: number | null) => (metric === 'prcp_mm' ? precipColor(v, maxP) : tempColor(v, -5, 30))
  return (
    <div style={{ height }} className="overflow-hidden rounded-xl border border-line">
      <MapContainer center={[20, 10]} zoom={compact ? 1 : 2} minZoom={1} worldCopyJump scrollWheelZoom={!compact} style={{ height: '100%', width: '100%' }}>
        <TileLayer key={theme} url={tiles} className={theme === 'dark' ? 'es-dark-tiles' : undefined} maxZoom={18} attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' />
        <LayersControl position="topright" collapsed={compact}>
          <LayersControl.Overlay checked name="Weather stations">
            <LayerGroup>
              {d.stations.map((s: any) => (
                <CircleMarker key={s.station_id} center={[s.latitude, s.longitude]} radius={compact ? 6 : 10}
                  pathOptions={{ color: '#ffffff', weight: 1.5, fillColor: color(s.value), fillOpacity: s.value == null ? 0.2 : 0.95 }}>
                  <Tooltip direction="top" offset={[0, -6]}>{s.station_name}: {s.value == null ? 'no data' : `${fmtNum(s.value, 1)} ${metric === 'prcp_mm' ? 'mm/yr' : '°C'}`}</Tooltip>
                  <Popup>
                    <p className="font-semibold">{s.station_name}</p>
                    <p className="text-xs opacity-75">{s.station_id} · {s.country} · {s.region}</p>
                    <p className="mt-1 text-xs">{s.latitude.toFixed(3)}°, {s.longitude.toFixed(3)}° · elev. {fmtNum(s.elevation_m)} m</p>
                    <p className="mt-1 text-xs">{METRIC_LABEL[metric]}: <b>{s.value == null ? '—' : fmtNum(s.value, 1)}</b> {metric === 'prcp_mm' ? 'mm/yr' : '°C'} ({fmtNum(s.days)} days)</p>
                    <p className="text-xs opacity-75">Record: {fmtDate(s.first_date)} – {fmtDate(s.last_date)}</p>
                  </Popup>
                </CircleMarker>
              ))}
            </LayerGroup>
          </LayersControl.Overlay>
          <LayersControl.Overlay checked={!compact} name="High-severity anomalies">
            <LayerGroup>
              {d.anomalies.filter((a: any) => a.latitude != null).map((a: any, i: number) => (
                <CircleMarker key={a.id} center={[a.latitude + 0.35 * Math.sin(i), a.longitude + 0.35 * Math.cos(i)]} radius={4}
                  pathOptions={{ color: SEVERITY_COLOR[a.severity], fillColor: SEVERITY_COLOR[a.severity], fillOpacity: 0.8, weight: 1 }}>
                  <Popup><p className="font-semibold capitalize">{a.severity} anomaly · {fmtDate(a.date)}</p><p className="text-xs">{a.station_name}</p><p className="mt-1 text-xs">{a.explanation}</p></Popup>
                </CircleMarker>
              ))}
            </LayerGroup>
          </LayersControl.Overlay>
          <LayersControl.Overlay checked={!compact} name="Stream sensors (simulated)">
            <LayerGroup>
              {d.sensors.map((s: any) => (
                <CircleMarker key={s.sensor_id} center={[s.latitude, s.longitude]} radius={14} pathOptions={{ color: 'var(--es-warning)', weight: 1.5, dashArray: '4 3', fill: false }}>
                  <Popup><p className="font-semibold">{s.sensor_id}</p><p className="text-xs">{s.simulated ? 'SIMULATED sensor co-located with the station' : 'Live sensor'}</p>
                    <p className="text-xs">Last seen {fmtDate(s.last_seen_at, true)}</p></Popup>
                </CircleMarker>
              ))}
            </LayerGroup>
          </LayersControl.Overlay>
        </LayersControl>
      </MapContainer>
    </div>
  )
}

export default function Geo() {
  const [metric, setMetric] = useState<Metric>('tavg_c')
  const [start, setStart] = useState('1991-01-01')
  const [end, setEnd] = useState('')
  const [region, setRegion] = useState('')
  const q = useQuery({ queryKey: ['geo', metric, start, end, region], queryFn: () => api.get<any>('/analytics/geo', { metric, start, end, region }) })
  const regions = useQuery({ queryKey: ['geo-regions'], queryFn: () => api.get<any>('/analytics/geo', { metric: 'tavg_c' }), select: (d) => [...new Set(d.stations.map((s: any) => s.region))] as string[] })
  return (
    <>
      <PageHeader title="Geospatial Analytics" description="Station observations, anomalies and stream sensors on an interactive map. All coordinates come from the source datasets." />
      <div className="card mb-4 grid grid-cols-2 gap-3 p-4 md:grid-cols-4">
        <Field label="Metric" htmlFor="g-metric"><Select id="g-metric" value={metric} onChange={(e) => setMetric(e.target.value as Metric)}>{Object.entries(METRIC_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Region" htmlFor="g-region"><Select id="g-region" value={region} onChange={(e) => setRegion(e.target.value)}><option value="">All regions</option>{regions.data?.map((r) => <option key={r}>{r}</option>)}</Select></Field>
        <Field label="From" htmlFor="g-start"><Input id="g-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
        <Field label="To" htmlFor="g-end"><Input id="g-end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" title={METRIC_LABEL[metric]} subtitle={`${start || 'start'} → ${end || 'latest'} · click a station for details; toggle layers top-right`}>
          <ClimateMap metric={metric} start={start || undefined} end={end || undefined} region={region || undefined} height={560} />
        </Card>
        <Card title="Stations" subtitle={q.data?.aggregation}>
          {q.isLoading ? <LoadingBlock /> : (
            <Table>
              <thead><tr><th>Station</th><th className="text-right">Value</th><th className="text-right">Days</th></tr></thead>
              <tbody>
                {[...(q.data?.stations ?? [])].sort((a: any, b: any) => (b.value ?? -999) - (a.value ?? -999)).map((s: any) => (
                  <tr key={s.station_id}><td><p className="text-sm">{s.station_name}</p><p className="text-[11px] text-fg-2">{s.country} · {s.latitude.toFixed(2)}, {s.longitude.toFixed(2)}</p></td>
                    <td className="text-right font-medium">{s.value == null ? '—' : fmtNum(s.value, 1)}</td><td className="text-right text-fg-2">{fmtNum(s.days)}</td></tr>
                ))}
              </tbody>
            </Table>
          )}
          <p className="mt-3 text-[11px] text-fg-2">{q.data?.note}</p>
        </Card>
      </div>
    </>
  )
}
