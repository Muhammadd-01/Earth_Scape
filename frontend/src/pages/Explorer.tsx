import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, XAxis, YAxis } from 'recharts'
import { Download, Table2, LineChart as LineIcon } from 'lucide-react'
import { api, downloadFile, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtNum, SERIES } from '../lib/format'
import { axisProps, ChartBox, ChartTooltip, gridProps, useStations } from '../components/charts'
import { Button, Card, EmptyState, Field, Input, LoadingBlock, PageHeader, Pagination, Select, Table, Tabs } from '../components/ui'
import { useToast } from '../components/ui/toast'

const METRICS = [['tavg_c', 'Mean temp (°C)'], ['tmax_c', 'Max temp (°C)'], ['tmin_c', 'Min temp (°C)'], ['prcp_mm', 'Precipitation (mm)']] as const

export default function Explorer() {
  const { can } = useAuth()
  const toast = useToast()
  const stations = useStations()
  const [ids, setIds] = useState<string[]>([])
  const [start, setStart] = useState('2000-01-01')
  const [end, setEnd] = useState('')
  const [gran, setGran] = useState<'day' | 'month' | 'year'>('year')
  const [metric, setMetric] = useState<string>('tavg_c')
  const [view, setView] = useState<'chart' | 'table'>('chart')
  const [page, setPage] = useState(1)
  const real = (stations.data ?? []).filter((s) => !s.simulated)
  const sel = ids.length ? ids : real.slice(0, 4).map((s) => s.station_id)
  const q = useQuery({ queryKey: ['explore', sel, start, end, gran], enabled: sel.length > 0, queryFn: () => api.get<any>('/analytics/explore', { station_ids: sel, start, end, granularity: gran, limit: gran === 'day' ? 20000 : 5000 }) })
  const summary = useQuery({ queryKey: ['explore-summary', sel, start, end], enabled: sel.length > 0, queryFn: () => api.get<any[]>('/analytics/explore/summary', { station_ids: sel, start, end }) })
  const tviews = useQuery({ queryKey: ['tableau-views'], queryFn: () => api.get<any[]>('/analytics/exports/tableau'), enabled: can('data:export') })

  const { chart, names } = useMemo(() => {
    const rows = q.data?.rows ?? []
    const by: Record<string, any> = {}
    const names: Record<string, string> = {}
    for (const r of rows) {
      const t = (r.period ?? r.date ?? '').slice(0, gran === 'year' ? 4 : gran === 'month' ? 7 : 10)
      by[t] ||= { t }
      by[t][r.station_id] = r[metric]
      names[r.station_id] = r.station_name
    }
    return { chart: Object.values(by), names }
  }, [q.data, metric, gran])

  const rows = q.data?.rows ?? []
  const csv = () => {
    const cols = Object.keys(rows[0] ?? {})
    const text = [cols.join(','), ...rows.map((r: any) => cols.map((c) => JSON.stringify(r[c] ?? '')).join(','))].join('\n')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' }))
    a.download = `earthscape-explore-${gran}.csv`
    a.click()
  }
  return (
    <>
      <PageHeader title="Data Explorer" description="Filter, aggregate and compare station observations. Aggregations run in MongoDB over every ingested daily record." />
      <div className="card mb-5 grid grid-cols-1 gap-3 p-4 md:grid-cols-2 xl:grid-cols-5">
        <div className="xl:col-span-2">
          <Field label="Stations (Ctrl/Cmd-click for several)" htmlFor="ex-st">
            <select id="ex-st" multiple value={sel} onChange={(e) => { setIds([...e.target.selectedOptions].map((o) => o.value)); setPage(1) }} className="input h-24 py-1">
              {real.map((s) => <option key={s.station_id} value={s.station_id}>{s.station_name} · {s.country}</option>)}
            </select>
          </Field>
        </div>
        <Field label="From" htmlFor="ex-from"><Input id="ex-from" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
        <Field label="To" htmlFor="ex-to"><Input id="ex-to" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Granularity" htmlFor="ex-g"><Select id="ex-g" value={gran} onChange={(e) => { setGran(e.target.value as any); setPage(1) }}><option value="day">Daily</option><option value="month">Monthly</option><option value="year">Annual</option></Select></Field>
          <Field label="Metric" htmlFor="ex-m"><Select id="ex-m" value={metric} onChange={(e) => setMetric(e.target.value)}>{METRICS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        </div>
      </div>

      <Card title={`${METRICS.find((m) => m[0] === metric)?.[1]} · ${gran === 'year' ? 'annual' : gran === 'month' ? 'monthly' : 'daily'}`}
        subtitle={q.data ? `${fmtNum(rows.length)} rows${q.data.truncated ? ' (truncated — narrow the date range)' : ''}` : undefined}
        actions={<>
          <Tabs tabs={[{ id: 'chart', label: 'Chart' }, { id: 'table', label: 'Table' }]} value={view} onChange={setView} />
          {can('data:export') && <Button variant="secondary" size="sm" icon={<Download className="h-3.5 w-3.5" />} disabled={!rows.length} onClick={csv}>CSV</Button>}
        </>}>
        {q.isLoading ? <LoadingBlock rows={8} /> : rows.length === 0 ? <EmptyState title="No observations match these filters" /> : view === 'chart' ? (
          <ChartBox height={360}>
            {gran === 'year' && metric === 'prcp_mm' ? (
              <BarChart data={chart} margin={{ left: -10, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="t" {...axisProps} /><YAxis {...axisProps} /><ChartTooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
                {Object.keys(names).map((id, i) => <Bar key={id} dataKey={id} name={names[id]} fill={SERIES[i % SERIES.length]} />)}</BarChart>
            ) : (
              <LineChart data={chart} margin={{ left: -10, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="t" {...axisProps} minTickGap={30} /><YAxis {...axisProps} /><ChartTooltip formatter={(v: any, n) => [v == null ? '—' : Number(v).toFixed(2), n]} /><Legend wrapperStyle={{ fontSize: 11 }} />
                {Object.keys(names).map((id, i) => <Line key={id} dataKey={id} name={names[id]} stroke={SERIES[i % SERIES.length]} dot={false} strokeWidth={1.6} connectNulls={false} />)}</LineChart>
            )}
          </ChartBox>
        ) : (<>
          <Table>
            <thead><tr><th>Station</th><th>{gran === 'day' ? 'Date' : 'Period'}</th>{gran !== 'day' && <th className="text-right">Days</th>}{METRICS.map(([k, v]) => <th key={k} className="text-right">{v}</th>)}</tr></thead>
            <tbody>{rows.slice((page - 1) * 50, page * 50).map((r: any, i: number) => (
              <tr key={i}><td>{r.station_name}</td><td className="text-xs">{fmtDate(r.period ?? r.date)}</td>{gran !== 'day' && <td className="text-right text-fg-2">{r.days}</td>}{METRICS.map(([k]) => <td key={k} className="text-right">{fmtNum(r[k], 1)}</td>)}</tr>
            ))}</tbody>
          </Table>
          <Pagination page={page} pageSize={50} total={rows.length} onChange={setPage} />
        </>)}
        {q.data?.note && <p className="mt-3 text-[11px] text-fg-2">{q.data.note}</p>}
      </Card>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Statistical summary" subtitle="Over the selected period">
          {summary.isLoading ? <LoadingBlock /> : (
            <Table>
              <thead><tr><th>Station</th><th className="text-right">Days</th><th>Range</th><th className="text-right">Mean T</th><th className="text-right">Min T</th><th className="text-right">Max T</th><th className="text-right">Mean daily rain</th><th className="text-right">Max daily rain</th></tr></thead>
              <tbody>{summary.data?.map((s) => (
                <tr key={s.id}><td>{s.station_name}</td><td className="text-right">{fmtNum(s.n)}</td><td className="text-xs text-fg-2">{fmtDate(s.first)} – {fmtDate(s.last)}</td>
                  <td className="text-right">{fmtNum(s.tavg_c_avg, 1)}</td><td className="text-right">{fmtNum(s.tmin_c_min, 1)}</td><td className="text-right">{fmtNum(s.tmax_c_max, 1)}</td><td className="text-right">{fmtNum(s.prcp_mm_avg, 2)}</td><td className="text-right">{fmtNum(s.prcp_mm_max, 1)}</td></tr>
              ))}</tbody>
            </Table>
          )}
        </Card>
        {can('data:export') && (
          <Card title="Tableau-ready exports" subtitle="Flat, typed extracts for Tableau, Power BI or R">
            <ul className="space-y-3">
              {tviews.data?.map((v) => (
                <li key={v.view} className="rounded-lg bg-surface-2 p-3">
                  <p className="flex items-center gap-2 text-sm font-medium">{v.view.includes('monthly') ? <Table2 className="h-4 w-4 text-primary-2" /> : <LineIcon className="h-4 w-4 text-primary-2" />}{v.view.replace(/_/g, ' ')}</p>
                  <p className="mt-1 text-xs text-fg-2">{v.description}</p>
                  <div className="mt-2 flex gap-1.5">{v.formats.map((f: string) => <Button key={f} variant="secondary" size="sm" onClick={() => downloadFile(`/analytics/exports/tableau/${v.view}`, { format: f }).catch((e) => toast.error('Export failed', errorMessage(e)))}>{f.toUpperCase()}</Button>)}</div>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </>
  )
}
