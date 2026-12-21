import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, ReferenceLine, XAxis, YAxis } from 'recharts'
import { AlertTriangle, BellRing, BrainCircuit, Cpu, Database, Radio, Rows3, Thermometer } from 'lucide-react'
import { api } from '../lib/api'
import { fmtCompact, fmtNum, MONTHS, SERIES, SEVERITY_COLOR, tempColor } from '../lib/format'
import type { ResultSource } from '../lib/types'
import { axisProps, ChartBox, ChartTooltip, gridProps, StationSelect, useStations } from '../components/charts'
import { Button, Card, CountUp, EmptyState, Kpi, PageHeader, QueryState, SourceNote } from '../components/ui'
import ClimateHero from '../components/globe/ClimateHero'
import { ClimateMap } from './Geo'

interface Kpis {
  total_datasets: number; total_records: number; active_data_sources: { stations: number; live_sensors: number; datasets: number }
  average_temperature_c: number | null; average_temperature_source: ResultSource | null; average_temperature_last_12m_c: number | null
  detected_anomalies: number; anomalies_unreviewed: number; active_jobs: number; ml_models: number; pending_alerts: number
}

const NoJob = ({ job }: { job: string }) => (
  <EmptyState title="No processed results yet" description={`Run the ${job} MapReduce job in Big Data Processing to populate this chart.`}
    action={<Link to="/processing"><Button size="sm" variant="secondary">Open processing</Button></Link>} />
)

export default function Overview() {
  const [station, setStation] = useState('')
  const kpis = useQuery({ queryKey: ['overview'], queryFn: () => api.get<Kpis>('/analytics/overview'), refetchInterval: 30000 })
  const k = kpis.data
  return (
    <>
      <PageHeader title="Climate Intelligence Overview" description="Key indicators computed from ingested datasets, Hadoop MapReduce outputs and trained models."
        actions={<StationSelect value={station} onChange={setStation} />} />
      <ClimateHero station={station} onStation={setStation} stats={{ records: k?.total_records, anomalies: k?.detected_anomalies, models: k?.ml_models }} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi index={0} loading={kpis.isLoading} label="Total datasets" value={<CountUp value={k?.total_datasets} format={(n) => fmtNum(Math.round(n))} />} icon={<Database className="h-4 w-4" />} sub="Ready for analysis" />
        <Kpi index={1} loading={kpis.isLoading} label="Total records" value={<CountUp value={k?.total_records} format={(n) => fmtCompact(Math.round(n))} />} icon={<Rows3 className="h-4 w-4" />} sub={`${fmtNum(k?.total_records)} rows ingested`} tone="info" />
        <Kpi index={2} loading={kpis.isLoading} label="Active data sources" value={<CountUp value={k?.active_data_sources.stations} format={(n) => fmtNum(Math.round(n))} />} icon={<Radio className="h-4 w-4" />} sub={`${k?.active_data_sources.live_sensors ?? 0} stream sensors reporting (last 5 min)`} />
        <Kpi index={3} loading={kpis.isLoading} label="Average temperature" value={k?.average_temperature_c != null ? <><CountUp value={k.average_temperature_c} format={(n) => fmtNum(n, 1)} /> °C</> : '—'} icon={<Thermometer className="h-4 w-4" />} tone="warning"
          sub={k?.average_temperature_source ? `All station-days · last 12 months ${fmtNum(k.average_temperature_last_12m_c, 1)} °C` : 'Run Temperature Analysis'} />
        <Kpi index={4} loading={kpis.isLoading} label="Detected anomalies" value={<CountUp value={k?.detected_anomalies} format={(n) => fmtNum(Math.round(n))} />} icon={<AlertTriangle className="h-4 w-4" />} tone="critical" sub={`${fmtNum(k?.anomalies_unreviewed)} awaiting review`} />
        <Kpi index={5} loading={kpis.isLoading} label="Active processing jobs" value={<CountUp value={k?.active_jobs} format={(n) => fmtNum(Math.round(n))} />} icon={<Cpu className="h-4 w-4" />} tone="info" sub="Queued or running on YARN" />
        <Kpi index={6} loading={kpis.isLoading} label="ML models" value={<CountUp value={k?.ml_models} format={(n) => fmtNum(Math.round(n))} />} icon={<BrainCircuit className="h-4 w-4" />} sub="Active model versions" />
        <Kpi index={7} loading={kpis.isLoading} label="Pending alerts" value={<CountUp value={k?.pending_alerts} format={(n) => fmtNum(Math.round(n))} />} icon={<BellRing className="h-4 w-4" />} tone="warning" sub="Open, not yet acknowledged" />
      </div>
      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <TemperatureTrend station={station} className="xl:col-span-2" />
        <AnomalyDistribution />
        <PrecipitationChart station={station} className="xl:col-span-2" />
        <RegionalComparison />
        <MonthlyHeatmap station={station} className="xl:col-span-2" />
        <IngestionActivity />
        <EmissionsChart className="xl:col-span-2" />
        <Card title="Station network" subtitle="Real GHCN station coordinates · mean temperature">
          <ClimateMap height={300} compact />
        </Card>
      </div>
    </>
  )
}

function TemperatureTrend({ station, className }: { station: string; className?: string }) {
  const q = useQuery({ queryKey: ['temp-trend', station], queryFn: () => api.get<any>('/analytics/temperature-trend', { station_ids: station ? [station] : [] }) })
  return (
    <Card className={className} title="Temperature anomaly trend" subtitle="Annual mean anomaly vs each station's 1991–2020 baseline (°C)">
      <QueryState query={q} empty={(d) => !d.source && <NoJob job="Climate Trend Analysis" />}>
        {(d) => {
          const data = station ? d.series.map((s: any) => ({ year: s.year, anomaly_c: s.anomaly_c, stations: 1 })) : d.mean_anomaly
          const trend = station ? d.trends[0] : null
          return (<>
            <ChartBox height={290}>
              <ComposedChart data={data} margin={{ left: -10, right: 8, top: 8 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="year" {...axisProps} />
                <YAxis {...axisProps} unit="°" />
                <ReferenceLine y={0} stroke="var(--es-text-2)" strokeOpacity={0.5} />
                <ChartTooltip formatter={(v: any, n) => [`${Number(v).toFixed(2)} °C`, n === 'anomaly_c' ? 'Anomaly' : n]} />
                <Bar dataKey="anomaly_c" radius={[3, 3, 0, 0]} maxBarSize={14}>
                  {data.map((r: any, i: number) => <Cell key={i} fill={r.anomaly_c >= 0 ? 'var(--es-critical)' : 'var(--es-info)'} fillOpacity={0.85} />)}
                </Bar>
              </ComposedChart>
            </ChartBox>
            <SourceNote source={d.source} extra={trend ? `Trend ${trend.slope_c_per_decade > 0 ? '+' : ''}${trend.slope_c_per_decade} °C/decade (R² ${trend.r2}, ${trend.years_used} years)` : d.note} />
          </>)
        }}
      </QueryState>
    </Card>
  )
}

function AnomalyDistribution() {
  const q = useQuery({ queryKey: ['anomaly-summary'], queryFn: () => api.get<any>('/ml/anomalies/summary') })
  return (
    <Card title="Anomaly distribution" subtitle="Detections by severity">
      <QueryState query={q} empty={(d) => Object.keys(d.by_severity).length === 0 && <EmptyState title="No anomalies detected yet" description="Run anomaly detection from Machine Learning." />}>
        {(d) => {
          const rows = ['critical', 'high', 'medium', 'low'].map((s) => ({ severity: s, count: d.by_severity[s] ?? 0 }))
          return (<>
            <ChartBox height={200}>
              <BarChart data={rows} layout="vertical" margin={{ left: 10, right: 16 }}>
                <XAxis type="number" {...axisProps} />
                <YAxis type="category" dataKey="severity" {...axisProps} width={60} />
                <ChartTooltip />
                <Bar dataKey="count" radius={[0, 4, 4, 0]}>{rows.map((r) => <Cell key={r.severity} fill={SEVERITY_COLOR[r.severity]} />)}</Bar>
              </BarChart>
            </ChartBox>
            <div className="mt-3 space-y-1.5 text-xs">
              {d.by_station.slice(0, 4).map((s: any) => (
                <div key={s.station_id} className="flex justify-between"><span className="truncate text-fg-2">{s.station_name}</span><span className="font-medium">{fmtNum(s.count)}</span></div>
              ))}
            </div>
            <SourceNote extra="z-score, rainfall percentile and Isolation Forest detections" />
          </>)
        }}
      </QueryState>
    </Card>
  )
}

function PrecipitationChart({ station, className }: { station: string; className?: string }) {
  const q = useQuery({ queryKey: ['precip', station], queryFn: () => api.get<any>('/analytics/precipitation', { station_ids: station ? [station] : [] }) })
  const stations = useStations()
  return (
    <Card className={className} title="Precipitation analysis" subtitle={station ? 'Monthly climatology: mean total per month (mm)' : 'Mean annual precipitation by station (years with ≥300 observed days)'}>
      <QueryState query={q} empty={(d) => !d.source && <NoJob job="Precipitation Analysis" />}>
        {(d) => {
          if (station) {
            const years = new Set(d.annual.filter((a: any) => a.days >= 300).map((a: any) => a.year)).size || 1
            const rows = [...d.monthly_climatology].sort((a: any, b: any) => a.month - b.month).map((m: any) => ({ month: MONTHS[m.month - 1], total: +(m.total_mm / years).toFixed(1), max: m.max_daily_mm }))
            return (<><ChartBox height={270}><ComposedChart data={rows} margin={{ left: -10, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="month" {...axisProps} /><YAxis {...axisProps} />
              <ChartTooltip formatter={(v: any, n) => [`${v} mm`, n === 'total' ? 'Mean monthly total' : 'Max daily rainfall']} />
              <Bar dataKey="total" fill="var(--es-info)" radius={[4, 4, 0, 0]} /><Line dataKey="max" stroke="var(--es-warning)" dot={false} strokeWidth={2} /><Legend wrapperStyle={{ fontSize: 11 }} /></ComposedChart></ChartBox>
              <SourceNote source={d.source} /></>)
          }
          const by: Record<string, number[]> = {}
          d.annual.filter((a: any) => a.days >= 300).forEach((a: any) => { (by[a.station_id] ||= []).push(a.total_mm) })
          const name = (id: string) => stations.data?.find((s) => s.station_id === id)?.station_name ?? id
          const rows = Object.entries(by).map(([id, v]) => ({ station: name(id), mean: +(v.reduce((x, y) => x + y, 0) / v.length).toFixed(0) })).sort((a, b) => b.mean - a.mean)
          return (<><ChartBox height={270}><BarChart data={rows} margin={{ left: -10, right: 8, bottom: 30 }}><CartesianGrid {...gridProps} />
            <XAxis dataKey="station" {...axisProps} angle={-25} textAnchor="end" interval={0} height={50} fontSize={10} /><YAxis {...axisProps} />
            <ChartTooltip formatter={(v: any) => [`${v} mm/yr`, 'Mean annual total']} /><Bar dataKey="mean" fill="var(--es-info)" radius={[4, 4, 0, 0]} /></BarChart></ChartBox>
            <SourceNote source={d.source} /></>)
        }}
      </QueryState>
    </Card>
  )
}

function RegionalComparison() {
  const q = useQuery({ queryKey: ['regional'], queryFn: () => api.get<any>('/analytics/regional') })
  return (
    <Card title="Regional climate comparison" subtitle="Mean of daily temperatures (°C)">
      <QueryState query={q} empty={(d) => !d.source && <NoJob job="Temperature Analysis" />}>
        {(d) => { const regions = [...d.regions].sort((a: any, b: any) => b.avg_c - a.avg_c); return (<>
          <ChartBox height={240}>
            <BarChart data={regions} margin={{ left: -10, right: 8 }}>
              <CartesianGrid {...gridProps} /><XAxis dataKey="region" {...axisProps} fontSize={10} interval={0} /><YAxis {...axisProps} />
              <ChartTooltip formatter={(v: any, n) => [`${Number(v).toFixed(1)} °C`, n === 'avg_c' ? 'Average' : n === 'max_c' ? 'Highest' : 'Lowest']} />
              <Bar dataKey="avg_c" radius={[4, 4, 0, 0]}>{regions.map((r: any, i: number) => <Cell key={i} fill={tempColor(r.avg_c)} />)}</Bar>
            </BarChart>
          </ChartBox>
          <SourceNote source={d.source} extra="regions are continents of the stations in the dataset" />
        </>) }}
      </QueryState>
    </Card>
  )
}

function MonthlyHeatmap({ station, className }: { station: string; className?: string }) {
  const stations = useStations()
  const sid = station || stations.data?.find((s) => !s.simulated)?.station_id || ''
  const q = useQuery({ queryKey: ['heatmap', sid], queryFn: () => api.get<any>('/analytics/monthly-heatmap', { station_id: sid }), enabled: !!sid })
  const name = stations.data?.find((s) => s.station_id === sid)?.station_name
  return (
    <Card className={className} title="Monthly temperature heatmap" subtitle={`${name ?? 'Station'} · mean monthly temperature by year (°C)`}>
      <QueryState query={q} empty={(d) => (!d.source || d.cells.length === 0) && <NoJob job="Temperature Analysis" />}>
        {(d) => <Heatmap cells={d.cells} source={d.source} />}
      </QueryState>
    </Card>
  )
}

function Heatmap({ cells, source }: { cells: { year: number; month: number; avg_c: number | null; days: number }[]; source: ResultSource }) {
  const { years, grid, min, max } = useMemo(() => {
    const years = [...new Set(cells.map((c) => c.year))].sort()
    const grid = new Map(cells.map((c) => [`${c.year}-${c.month}`, c]))
    const vals = cells.filter((c) => c.avg_c != null && c.days >= 20).map((c) => c.avg_c as number)
    return { years, grid, min: Math.min(...vals), max: Math.max(...vals) }
  }, [cells])
  return (
    <>
      <div className="overflow-x-auto">
        <div className="inline-grid gap-[2px]" style={{ gridTemplateColumns: `28px repeat(${years.length}, minmax(9px, 1fr))` }}>
          {MONTHS.map((m, mi) => (
            <div key={m} className="contents">
              <span className="pr-1 text-right text-[9px] leading-[14px] text-fg-2">{m}</span>
              {years.map((y) => {
                const c = grid.get(`${y}-${mi + 1}`)
                const ok = c && c.avg_c != null && c.days >= 20
                return <span key={y} title={c ? `${m} ${y}: ${c.avg_c?.toFixed(1)} °C (${c.days} days)` : `${m} ${y}: no data`}
                  className="h-[14px] rounded-[2px]" style={{ background: ok ? tempColor(c!.avg_c, min, max) : 'var(--es-surface-2)', opacity: ok ? 1 : 0.4 }} />
              })}
            </div>
          ))}
          <span />
          {years.map((y) => <span key={y} className="text-center text-[8px] text-fg-2">{y % 10 === 0 ? y : ''}</span>)}
        </div>
      </div>
      <div className="mt-3 flex items-center gap-2 text-[10px] text-fg-2">
        <span>{min.toFixed(0)} °C</span>
        <span className="h-2 w-40 rounded" style={{ background: `linear-gradient(90deg, ${[0, .2, .4, .6, .8, 1].map((t) => tempColor(min + t * (max - min), min, max)).join(',')})` }} />
        <span>{max.toFixed(0)} °C</span><span className="ml-2">Grey: fewer than 20 observed days</span>
      </div>
      <SourceNote source={source} />
    </>
  )
}

function IngestionActivity() {
  const q = useQuery({ queryKey: ['ingest-activity'], queryFn: () => api.get<any[]>('/analytics/ingestion-activity') })
  return (
    <Card title="Dataset ingestion activity" subtitle="Records ingested per day">
      <QueryState query={q} empty={(d) => d.length === 0 && <EmptyState title="No uploads yet" />}>
        {(d) => {
          const by: Record<string, any> = {}
          d.forEach((r) => { by[r.date] ||= { date: r.date, records: 0, datasets: 0 }; by[r.date].records += r.records; by[r.date].datasets += r.datasets })
          return (<ChartBox height={240}><AreaChart data={Object.values(by)} margin={{ left: -10, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="date" {...axisProps} /><YAxis {...axisProps} tickFormatter={fmtCompact} />
            <ChartTooltip formatter={(v: any, n) => [fmtNum(Number(v)), n]} /><Area dataKey="records" stroke="var(--es-s1)" fill="var(--es-s1)" fillOpacity={0.2} /></AreaChart></ChartBox>)
        }}
      </QueryState>
    </Card>
  )
}

function EmissionsChart({ className }: { className?: string }) {
  const q = useQuery({ queryKey: ['emissions'], queryFn: () => api.get<any>('/analytics/emissions') })
  return (
    <Card className={className} title="Greenhouse gas emissions" subtitle="World CO2 by source category since 1950 (Mt CO2)">
      <QueryState query={q} empty={(d) => !d.source && <NoJob job="Greenhouse Gas Analysis" />}>
        {(d) => {
          const cats = ['Coal', 'Oil', 'Gas', 'Cement', 'Flaring', 'Other industry']
          const by: Record<number, any> = {}
          d.categories.filter((c: any) => c.year >= 1950 && cats.includes(c.category)).forEach((c: any) => { by[c.year] ||= { year: c.year }; by[c.year][c.category] = Math.round(c.value_mt) })
          return (<><ChartBox height={280}><AreaChart data={Object.values(by)} margin={{ left: 0, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="year" {...axisProps} /><YAxis {...axisProps} tickFormatter={fmtCompact} />
            <ChartTooltip formatter={(v: any, n) => [`${fmtNum(Number(v))} Mt`, n]} /><Legend wrapperStyle={{ fontSize: 11 }} />
            {cats.map((c, i) => <Area key={c} dataKey={c} stackId="1" stroke={SERIES[i]} fill={SERIES[i]} fillOpacity={0.55} />)}</AreaChart></ChartBox>
            <SourceNote source={d.source} extra="sum of country rows (ISO-3) in the OWID dataset; land-use change excluded" /></>)
        }}
      </QueryState>
    </Card>
  )
}
