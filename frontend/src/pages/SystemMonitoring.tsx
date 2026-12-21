import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CartesianGrid, Legend, Line, LineChart, XAxis, YAxis } from 'recharts'
import { Activity, Cpu, Database, HardDrive, MemoryStick, Server } from 'lucide-react'
import { api } from '../lib/api'
import { fmtBytes, fmtDate, fmtDuration, fmtNum } from '../lib/format'
import { axisProps, ChartBox, ChartTooltip, gridProps } from '../components/charts'
import { AvailabilityPanel, ClusterPanel } from '../components/compliance'
import { Badge, Card, EmptyState, EngineBadge, Kpi, LoadingBlock, PageHeader, Pagination, ProgressBar, Select, StatusBadge, Table, Tabs } from '../components/ui'

export default function SystemMonitoring() {
  const [tab, setTab] = useState<'health' | 'availability' | 'cluster' | 'performance' | 'jobs' | 'events' | 'audit'>('health')
  return (
    <>
      <PageHeader title="System Monitoring" description="Live measurements of the platform's services and resources. Anything that cannot be measured is shown as unavailable, never estimated." />
      <Tabs tabs={[{ id: 'health', label: 'Service health' }, { id: 'availability', label: 'Availability' }, { id: 'cluster', label: 'Instances' }, { id: 'performance', label: 'Performance' }, { id: 'jobs', label: 'Job history' }, { id: 'events', label: 'System events' }, { id: 'audit', label: 'Audit log' }]} value={tab} onChange={setTab} />
      {tab === 'health' && <Health />}
      {tab === 'availability' && <AvailabilityPanel />}
      {tab === 'cluster' && <ClusterPanel />}
      {tab === 'performance' && <Performance />}
      {tab === 'jobs' && <JobHistory />}
      {tab === 'events' && <Events />}
      {tab === 'audit' && <Audit />}
    </>
  )
}

function Health() {
  const h = useQuery({ queryKey: ['mon-health'], queryFn: () => api.get<any>('/monitoring/health'), refetchInterval: 15000 })
  const m = useQuery({ queryKey: ['mon-metrics'], queryFn: () => api.get<any>('/monitoring/metrics'), refetchInterval: 10000 })
  const r = m.data?.resources
  if (h.isLoading) return <LoadingBlock rows={8} />
  const d = h.data
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        {d?.services.map((s: any) => (
          <div key={s.name} className="card p-4">
            <div className="flex items-center justify-between"><p className="text-sm font-medium">{s.name}</p><span className={`h-2.5 w-2.5 rounded-full ${s.status === 'up' ? 'bg-success' : s.status === 'degraded' ? 'bg-warning' : s.status === 'not_installed' ? 'bg-fg-2/40' : 'bg-critical'}`} /></div>
            <StatusBadge status={s.status} />
            <p className="mt-2 text-[11px] text-fg-2">{s.detail}</p>
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="CPU" value={r ? `${r.cpu_percent.toFixed(0)} %` : '—'} icon={<Cpu className="h-4 w-4" />} sub={r ? `${r.cpu_count} logical cores · host-wide` : 'unavailable'} loading={m.isLoading} />
        <Kpi label="Memory" value={r ? `${r.memory.percent.toFixed(0)} %` : '—'} icon={<MemoryStick className="h-4 w-4" />} tone="info" sub={r ? `${fmtBytes(r.memory.used_bytes)} of ${fmtBytes(r.memory.total_bytes)}` : 'unavailable'} loading={m.isLoading} />
        <Kpi label="Disk" value={r ? `${r.disk.percent.toFixed(0)} %` : '—'} icon={<HardDrive className="h-4 w-4" />} tone={r?.disk.percent > 90 ? 'critical' : 'warning'} sub={r ? `${fmtBytes(r.disk.used_bytes)} of ${fmtBytes(r.disk.total_bytes)}` : 'unavailable'} loading={m.isLoading} />
        <Kpi label="Backend process" value={r ? fmtBytes(r.backend_process.rss_bytes) : '—'} icon={<Server className="h-4 w-4" />} sub={r ? `${r.backend_process.threads} threads` : 'unavailable'} loading={m.isLoading} />
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="HDFS" subtitle={d?.hdfs.url}>
          {d?.hdfs.connected ? (
            <dl className="space-y-1.5 text-sm">{[['NameNode state', d.hdfs.state], ['Live DataNodes', d.hdfs.live_datanodes], ['Safe mode', d.hdfs.safe_mode ? 'ON' : 'off'], ['Files', fmtNum(d.hdfs.files_total)], ['Blocks', fmtNum(d.hdfs.blocks_total)], ['Root', d.hdfs.root]].map(([k, v]) => <div key={k as string} className="flex justify-between"><dt className="text-fg-2">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>
          ) : <p className="text-sm text-critical">{d?.hdfs.error ?? 'unavailable'}</p>}
        </Card>
        <Card title="YARN" subtitle={d?.yarn.connected ? `Hadoop ${d.yarn.hadoop_version}` : undefined}>
          {d?.yarn.connected ? (<>
            <dl className="space-y-1.5 text-sm">{[['State', d.yarn.state], ['Active nodes', d.yarn.active_nodes], ['Running apps', d.yarn.apps_running], ['Completed apps', d.yarn.apps_completed], ['Failed apps', d.yarn.apps_failed], ['vCores', d.yarn.vcores_total]].map(([k, v]) => <div key={k as string} className="flex justify-between"><dt className="text-fg-2">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>
            <p className="mb-1 mt-3 text-xs text-fg-2">Memory allocated {fmtNum(d.yarn.memory_allocated_mb)} / {fmtNum(d.yarn.memory_total_mb)} MB</p>
            <ProgressBar value={(d.yarn.memory_allocated_mb / Math.max(1, d.yarn.memory_total_mb)) * 100} />
          </>) : <p className="text-sm text-critical">{d?.yarn.error ?? 'unavailable'}</p>}
        </Card>
        <Card title="MongoDB & streaming" subtitle={d?.mongo.version ? `MongoDB ${d.mongo.version}` : undefined}>
          {d?.mongo.connected ? (
            <dl className="space-y-1.5 text-sm">{[['Ping', `${d.mongo.ping_ms} ms`], ['Connections', d.mongo.connections_current], ['Documents', fmtNum(d.mongo.objects)], ['Data size', fmtBytes(d.mongo.data_size_bytes)], ['Index size', fmtBytes(d.mongo.index_size_bytes)], ['Stream mode', d.streaming.mode], ['Events received', fmtNum(d.streaming.events_received)], ['WebSocket clients', d.streaming.websocket_clients]].map(([k, v]) => <div key={k as string} className="flex justify-between"><dt className="text-fg-2">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>
          ) : <p className="text-sm text-critical">unavailable</p>}
        </Card>
      </div>
      <p className="text-xs text-fg-2">Uptime is measured, not assumed: the Availability tab compares health snapshots recorded by every backend instance (5-minute periods, announced maintenance excluded) against the 99 % target.</p>
    </div>
  )
}

function Performance() {
  const [hours, setHours] = useState(6)
  const hist = useQuery({ queryKey: ['mon-history', hours], queryFn: () => api.get<any[]>('/monitoring/history', { hours }), refetchInterval: 60000 })
  const m = useQuery({ queryKey: ['mon-metrics'], queryFn: () => api.get<any>('/monitoring/metrics'), refetchInterval: 10000 })
  const data = (hist.data ?? []).map((r) => ({ ...r, t: new Date(r.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) }))
  const a = m.data?.api
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Requests (last hour)" value={fmtNum(a?.requests)} icon={<Activity className="h-4 w-4" />} loading={m.isLoading} />
        <Kpi label="Server errors (5xx)" value={fmtNum(a?.failed_requests)} icon={<Activity className="h-4 w-4" />} tone="critical" sub={`${fmtNum(a?.client_errors)} client errors (4xx)`} loading={m.isLoading} />
        <Kpi label="Median latency" value={a?.p50_ms != null ? `${a.p50_ms.toFixed(0)} ms` : '—'} icon={<Activity className="h-4 w-4" />} tone="info" loading={m.isLoading} />
        <Kpi label="p95 latency" value={a?.p95_ms != null ? `${a.p95_ms.toFixed(0)} ms` : '—'} icon={<Activity className="h-4 w-4" />} tone="warning" loading={m.isLoading} />
      </div>
      <Card title="Resource usage over time" subtitle="Snapshots recorded every minute by the backend" actions={<Select aria-label="Window" value={hours} onChange={(e) => setHours(+e.target.value)} className="h-8 w-auto text-xs"><option value={1}>1 hour</option><option value={6}>6 hours</option><option value={24}>24 hours</option><option value={168}>7 days</option></Select>}>
        {data.length === 0 ? <EmptyState title="No snapshots recorded in this window" /> : (
          <ChartBox height={260}><LineChart data={data} margin={{ left: -10, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="t" {...axisProps} minTickGap={50} /><YAxis {...axisProps} unit="%" domain={[0, 100]} /><ChartTooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
            <Line dataKey="cpu_percent" name="CPU" stroke="var(--es-s1)" dot={false} isAnimationActive={false} /><Line dataKey="memory_percent" name="Memory" stroke="var(--es-info)" dot={false} isAnimationActive={false} /><Line dataKey="disk_percent" name="Disk" stroke="var(--es-warning)" dot={false} isAnimationActive={false} /></LineChart></ChartBox>
        )}
      </Card>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title="API latency (per minute)">
          <ChartBox height={220}><LineChart data={data} margin={{ left: -10, right: 8 }}><CartesianGrid {...gridProps} /><XAxis dataKey="t" {...axisProps} minTickGap={50} /><YAxis {...axisProps} unit="ms" /><ChartTooltip /><Legend wrapperStyle={{ fontSize: 11 }} />
            <Line dataKey="avg_ms" name="Average" stroke="var(--es-s1)" dot={false} isAnimationActive={false} /><Line dataKey="p95_ms" name="p95" stroke="var(--es-critical)" dot={false} isAnimationActive={false} /></LineChart></ChartBox>
        </Card>
        <Card title="Slowest routes (last hour)">
          <Table><thead><tr><th>Route</th><th className="text-right">Calls</th><th className="text-right">Errors</th><th className="text-right">p95</th></tr></thead>
            <tbody>{[...(a?.routes ?? [])].sort((x: any, y: any) => y.p95_ms - x.p95_ms).slice(0, 10).map((r: any) => <tr key={r.route}><td className="font-mono text-[11px]">{r.route}</td><td className="text-right">{r.count}</td><td className="text-right">{r.errors}</td><td className="text-right">{r.p95_ms.toFixed(0)} ms</td></tr>)}</tbody></Table>
        </Card>
      </div>
    </div>
  )
}

function JobHistory() {
  const q = useQuery({ queryKey: ['mon-jobs'], queryFn: () => api.get<any[]>('/monitoring/jobs') })
  if (q.isLoading) return <LoadingBlock />
  const rows = q.data ?? []
  const ok = rows.filter((j) => j.status === 'succeeded')
  return (
    <Card title="MapReduce job history" subtitle={`${rows.length} most recent jobs · ${ok.length} succeeded · average ${fmtDuration(ok.reduce((a, j) => a + (j.duration_seconds ?? 0), 0) / Math.max(1, ok.length))}`}>
      <Table><thead><tr><th>Job</th><th>Engine</th><th>Status</th><th className="text-right">Duration</th><th className="text-right">Records out</th><th>Started</th></tr></thead>
        <tbody>{rows.map((j) => <tr key={j.id}><td><p>{j.name}</p><p className="font-mono text-[10px] text-fg-2">{j.hadoop_job_id}</p></td><td><EngineBadge engine={j.engine} /></td><td><StatusBadge status={j.status} /></td><td className="text-right">{fmtDuration(j.duration_seconds)}</td><td className="text-right">{fmtNum(j.results?.records)}</td><td className="text-xs text-fg-2">{fmtDate(j.created_at, true)}</td></tr>)}</tbody></Table>
    </Card>
  )
}

function Events() {
  const [level, setLevel] = useState('')
  const q = useQuery({ queryKey: ['mon-events', level], queryFn: () => api.get<any[]>('/monitoring/events', { level, limit: 200 }), refetchInterval: 30000 })
  return (
    <Card title="System events" subtitle="Warnings and errors logged by backend services" actions={<Select aria-label="Level" value={level} onChange={(e) => setLevel(e.target.value)} className="h-8 w-auto text-xs"><option value="">All levels</option><option value="WARNING">Warning</option><option value="ERROR">Error</option><option value="INFO">Info</option></Select>}>
      {q.isLoading ? <LoadingBlock /> : q.data?.length === 0 ? <EmptyState icon={<Database className="h-5 w-5" />} title="No events" /> : (
        <Table><thead><tr><th>Time</th><th>Level</th><th>Source</th><th>Message</th></tr></thead>
          <tbody>{q.data?.map((e) => <tr key={e.id}><td className="whitespace-nowrap text-xs text-fg-2">{fmtDate(e.at, true)}</td><td><Badge tone={e.level === 'ERROR' ? 'critical' : e.level === 'WARNING' ? 'warning' : 'info'}>{e.level}</Badge></td><td className="font-mono text-[11px]">{e.source ?? e.logger}</td><td className="max-w-[600px] break-words text-xs">{e.message}</td></tr>)}</tbody></Table>
      )}
    </Card>
  )
}

function Audit() {
  const [page, setPage] = useState(1)
  const q = useQuery({ queryKey: ['audit', page], queryFn: () => api.get<any>('/admin/audit', { page, page_size: 50 }) })
  return (
    <Card title="Audit log" subtitle="Every successful state-changing API request, with user and IP">
      {q.isLoading ? <LoadingBlock /> : (<>
        <Table><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Status</th><th>IP</th></tr></thead>
          <tbody>{q.data?.items.map((e: any) => <tr key={e.id}><td className="whitespace-nowrap text-xs text-fg-2">{fmtDate(e.at, true)}</td><td className="text-xs">{e.user_email ?? '—'}</td><td className="font-mono text-[11px]">{e.method} {e.path}</td><td className="text-xs">{e.status}</td><td className="text-xs text-fg-2">{e.ip}</td></tr>)}</tbody></Table>
        <Pagination page={page} pageSize={50} total={q.data?.total ?? 0} onChange={setPage} />
      </>)}
    </Card>
  )
}
