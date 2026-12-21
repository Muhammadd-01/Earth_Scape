import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, Legend, XAxis, YAxis } from 'recharts'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtNum, SEVERITY_COLOR } from '../lib/format'
import type { Anomaly, Paged } from '../lib/types'
import { axisProps, ChartBox, ChartTooltip, gridProps, StationSelect } from '../components/charts'
import { Button, Card, EmptyState, Field, Input, Kpi, LoadingBlock, Modal, PageHeader, Pagination, QueryState, Select, SeverityBadge, StatusBadge, Table, Textarea } from '../components/ui'
import { useToast } from '../components/ui/toast'
import { AlertTriangle, CheckCircle2, Search, XCircle } from 'lucide-react'

export default function Anomalies() {
  const [station, setStation] = useState('')
  const [severity, setSeverity] = useState('')
  const [method, setMethod] = useState('')
  const [status, setStatus] = useState('')
  const [start, setStart] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<Anomaly | null>(null)
  const summary = useQuery({ queryKey: ['anomaly-summary'], queryFn: () => api.get<any>('/ml/anomalies/summary') })
  const list = useQuery({ queryKey: ['anomalies', station, severity, method, status, start, page], queryFn: () => api.get<Paged<Anomaly>>('/ml/anomalies', { station_id: station, severity, metric: method, status, start, page, page_size: 25 }) })
  const s = summary.data
  const yearly = useMemo(() => {
    const by: Record<number, any> = {}
    s?.by_year.forEach((r: any) => { by[r.year] ||= { year: r.year }; by[r.year][r.severity] = r.count })
    return Object.values(by)
  }, [s])
  const total = Object.values(s?.by_severity ?? {}).reduce((a: number, b: any) => a + b, 0) as number
  return (
    <>
      <PageHeader title="Anomaly Detection" description="Unusual temperature and rainfall days found by three independent methods. There is no labelled ground truth, so detections are candidates for analyst review, not confirmed events." />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Total detections" value={fmtNum(total)} icon={<AlertTriangle className="h-4 w-4" />} tone="critical" loading={summary.isLoading} />
        <Kpi label="Critical / high" value={fmtNum((s?.by_severity.critical ?? 0) + (s?.by_severity.high ?? 0))} icon={<AlertTriangle className="h-4 w-4" />} tone="warning" loading={summary.isLoading} />
        <Kpi label="Temperature anomalies" value={fmtNum(s?.by_metric.tavg_c)} icon={<Search className="h-4 w-4" />} tone="info" loading={summary.isLoading} sub="z-score or Isolation Forest" />
        <Kpi label="Rainfall extremes" value={fmtNum(s?.by_metric.prcp_mm)} icon={<Search className="h-4 w-4" />} loading={summary.isLoading} sub="Above the station's 99.5th percentile" />
      </div>
      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Detections per year by severity">
          {summary.isLoading ? <LoadingBlock /> : (
            <ChartBox height={260}><BarChart data={yearly} margin={{ left: -10, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="year" {...axisProps} /><YAxis {...axisProps} /><ChartTooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
              {['low', 'medium', 'high', 'critical'].map((k) => <Bar key={k} dataKey={k} stackId="a" fill={SEVERITY_COLOR[k]} />)}</BarChart></ChartBox>
          )}
        </Card>
        <Card title="By station">
          <ul className="space-y-2 text-sm">{s?.by_station.map((r: any) => (
            <li key={r.station_id}><button onClick={() => { setStation(r.station_id); setPage(1) }} className="flex w-full items-center justify-between rounded-md px-2 py-1 hover:bg-surface-2"><span className="truncate">{r.station_name}</span><span className="font-medium">{fmtNum(r.count)}</span></button></li>
          ))}</ul>
        </Card>
      </div>
      <Card className="mt-6" title="Detections">
        <div className="mb-4 flex flex-wrap gap-2">
          <StationSelect value={station} onChange={(v) => { setStation(v); setPage(1) }} />
          <Select aria-label="Severity" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1) }} className="w-auto"><option value="">All severities</option>{['critical', 'high', 'medium', 'low'].map((x) => <option key={x}>{x}</option>)}</Select>
          <Select aria-label="Metric" value={method} onChange={(e) => { setMethod(e.target.value); setPage(1) }} className="w-auto"><option value="">All metrics</option><option value="tavg_c">Temperature</option><option value="prcp_mm">Precipitation</option></Select>
          <Select aria-label="Review status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }} className="w-auto"><option value="">Any status</option>{['new', 'investigating', 'confirmed', 'dismissed'].map((x) => <option key={x}>{x}</option>)}</Select>
          <Input aria-label="From date" type="date" value={start} onChange={(e) => { setStart(e.target.value); setPage(1) }} className="w-auto" />
        </div>
        <QueryState query={list} empty={(d) => d.items.length === 0 && <EmptyState title="No anomalies match" description="Adjust the filters or run detection from Machine Learning." />}>
          {(d) => (<>
            <Table>
              <thead><tr><th>Date</th><th>Station</th><th>Metric</th><th className="text-right">Value</th><th className="text-right">Expected</th><th className="text-right">z</th><th>Method</th><th>Severity</th><th>Status</th></tr></thead>
              <tbody>{d.items.map((a) => (
                <tr key={a.id} className="cursor-pointer" onClick={() => setOpen(a)}>
                  <td className="whitespace-nowrap text-xs">{fmtDate(a.date)}</td><td>{a.station_name}</td><td className="text-xs">{a.metric === 'prcp_mm' ? 'Rainfall' : 'Temperature'}</td>
                  <td className="text-right">{fmtNum(a.value, 1)}</td><td className="text-right text-fg-2">{fmtNum(a.expected, 1)}</td><td className="text-right">{fmtNum(a.zscore, 1)}</td>
                  <td className="text-xs">{a.method.replace('_', ' ')}</td><td><SeverityBadge severity={a.severity} /></td><td><StatusBadge status={a.status} /></td>
                </tr>
              ))}</tbody>
            </Table>
            <Pagination page={page} pageSize={25} total={d.total} onChange={setPage} />
          </>)}
        </QueryState>
      </Card>
      {open && <AnomalyReview anomaly={open} onClose={() => setOpen(null)} />}
    </>
  )
}

function AnomalyReview({ anomaly: a, onClose }: { anomaly: Anomaly; onClose: () => void }) {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const [note, setNote] = useState('')
  const upd = useMutation({
    mutationFn: (status: string) => api.patch<Anomaly>(`/ml/anomalies/${a.id}`, { status, note: note || undefined }),
    onSuccess: (r) => { toast.success(`Marked ${r.status}`); qc.invalidateQueries({ queryKey: ['anomalies'] }); qc.invalidateQueries({ queryKey: ['overview'] }); onClose() },
    onError: (e) => toast.error('Update failed', errorMessage(e)),
  })
  return (
    <Modal open onClose={onClose} title={`${a.station_name} · ${fmtDate(a.date)}`}>
      <div className="space-y-4 text-sm">
        <div className="flex gap-2"><SeverityBadge severity={a.severity} /><StatusBadge status={a.status} /></div>
        <p>{a.explanation}</p>
        <div className="grid grid-cols-3 gap-2 text-center text-xs">
          <div className="rounded-lg bg-surface-2 p-2"><p className="text-fg-2">Observed</p><p className="text-base font-semibold">{fmtNum(a.value, 1)}</p></div>
          <div className="rounded-lg bg-surface-2 p-2"><p className="text-fg-2">Expected</p><p className="text-base font-semibold">{fmtNum(a.expected, 1)}</p></div>
          <div className="rounded-lg bg-surface-2 p-2"><p className="text-fg-2">z-score</p><p className="text-base font-semibold">{fmtNum(a.zscore, 2)}</p></div>
        </div>
        <p className="text-xs text-fg-2">Coordinates {a.latitude?.toFixed(3)}, {a.longitude?.toFixed(3)} · method {a.method}</p>
        {a.notes && a.notes.length > 0 && <ul className="space-y-1 rounded-lg bg-surface-2 p-3 text-xs">{a.notes.map((n, i) => <li key={i}><b>{n.by}</b> · {fmtDate(n.at, true)}: {n.text}</li>)}</ul>}
        {can('anomalies:investigate') && (<>
          <Field label="Review note" htmlFor="an-note"><Textarea id="an-note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="What did you check?" /></Field>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" icon={<Search className="h-3.5 w-3.5" />} loading={upd.isPending} onClick={() => upd.mutate('investigating')}>Investigating</Button>
            <Button size="sm" icon={<CheckCircle2 className="h-3.5 w-3.5" />} loading={upd.isPending} onClick={() => upd.mutate('confirmed')}>Confirm</Button>
            <Button variant="ghost" size="sm" icon={<XCircle className="h-3.5 w-3.5" />} loading={upd.isPending} onClick={() => upd.mutate('dismissed')}>Dismiss</Button>
          </div>
        </>)}
      </div>
    </Modal>
  )
}
