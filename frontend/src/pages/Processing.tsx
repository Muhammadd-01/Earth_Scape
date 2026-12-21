import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Cpu, ExternalLink, Play, RotateCcw, Server, Square } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtDuration, fmtNum, fmtRelative } from '../lib/format'
import type { Dataset, Job, Paged } from '../lib/types'
import { useWsListener } from '../lib/ws'
import { Badge, Button, Card, EmptyState, EngineBadge, Field, Input, LoadingBlock, Modal, PageHeader, Pagination, ProgressBar, QueryState, Select, StatusBadge, Table } from '../components/ui'
import { useToast } from '../components/ui/toast'

interface JobDef { job_type: string; name: string; description: string; input_category: string | string[]; output_area: string; mapper: string; reducer: string; last_run: Job | null }

export default function Processing() {
  const { can } = useAuth()
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const [statusF, setStatusF] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const [launch, setLaunch] = useState<JobDef | null>(null)
  const defs = useQuery({ queryKey: ['job-defs'], queryFn: () => api.get<JobDef[]>('/jobs/definitions') })
  const cluster = useQuery({ queryKey: ['cluster'], queryFn: () => api.get<any>('/jobs/cluster'), refetchInterval: 15000 })
  const jobs = useQuery({ queryKey: ['jobs', page, statusF], queryFn: () => api.get<Paged<Job>>('/jobs', { page, page_size: 15, status: statusF }), refetchInterval: 10000 })
  useWsListener((m) => { if (m.channel === 'jobs' && (m.type === 'job_status' || m.type === 'job_progress')) { qc.invalidateQueries({ queryKey: ['jobs'] }); qc.invalidateQueries({ queryKey: ['job', m.data.id] }); if (['succeeded', 'failed', 'cancelled'].includes(m.data.status)) qc.invalidateQueries({ queryKey: ['job-defs'] }) } }, [])
  const y = cluster.data?.yarn
  return (
    <>
      <PageHeader title="Big Data Processing" description="Hadoop Streaming MapReduce jobs over the HDFS raw zone. Outputs land in /earthscape/processed and feed the dashboards." />
      <div className="card mb-6 flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3 text-xs">
        <span className="flex items-center gap-2 text-sm font-medium"><Server className="h-4 w-4 text-primary-2" />YARN ResourceManager</span>
        {cluster.isLoading ? <span className="text-fg-2">checking…</span> : y?.connected ? (<>
          <Badge tone="success">{y.state}</Badge>
          <span className="text-fg-2">Hadoop {y.hadoop_version}</span>
          <span className="text-fg-2">{y.active_nodes} active NodeManager(s)</span>
          <span className="text-fg-2">{y.apps_running} running · {y.apps_completed} completed · {y.apps_failed} failed apps</span>
          <span className="text-fg-2">Memory {fmtNum(y.memory_allocated_mb)} / {fmtNum(y.memory_total_mb)} MB</span>
        </>) : <><Badge tone="critical">unreachable</Badge><span className="text-fg-2">Jobs fall back to the local streaming runner (clearly labelled, not distributed).</span></>}
        <span className="ml-auto text-fg-2">Configured engine: <b className="text-fg">{cluster.data?.configured_engine ?? '—'}</b></span>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
        {defs.isLoading && <LoadingBlock />}
        {defs.data?.map((d) => (
          <div key={d.job_type} className="card flex flex-col p-4">
            <div className="flex items-start justify-between gap-2">
              <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/12 text-primary-2"><Cpu className="h-4 w-4" /></span>
              {d.last_run && <StatusBadge status={d.last_run.status} />}
            </div>
            <p className="mt-3 text-sm font-semibold">{d.name}</p>
            <p className="mt-1 line-clamp-3 flex-1 text-xs text-fg-2">{d.description}</p>
            <p className="mt-2 font-mono text-[10px] text-fg-2">{d.mapper} → {d.reducer}</p>
            <p className="mt-1 text-[11px] text-fg-2">{d.last_run ? `Last run ${fmtRelative(d.last_run.created_at)} · ${fmtDuration(d.last_run.duration_seconds)}` : 'Never run'}</p>
            {can('jobs:execute') && <Button size="sm" className="mt-3" icon={<Play className="h-3.5 w-3.5" />} onClick={() => setLaunch(d)}>Run job</Button>}
          </div>
        ))}
      </div>

      <Card className="mt-6" title="Job history" actions={<Select aria-label="Filter by status" value={statusF} onChange={(e) => { setStatusF(e.target.value); setPage(1) }} className="h-8 w-auto text-xs"><option value="">All statuses</option>{['queued', 'running', 'succeeded', 'failed', 'cancelled'].map((s) => <option key={s}>{s}</option>)}</Select>}>
        <QueryState query={jobs} empty={(d) => d.items.length === 0 && <EmptyState title="No jobs yet" description="Run a MapReduce job above." />}>
          {(d) => (<>
            <Table>
              <thead><tr><th>Job</th><th>Engine</th><th>Status</th><th>Progress</th><th className="text-right">Duration</th><th className="text-right">Output records</th><th>Started</th></tr></thead>
              <tbody>
                {d.items.map((j) => (
                  <tr key={j.id} className="cursor-pointer" onClick={() => setOpen(j.id)}>
                    <td><p className="font-medium">{j.name}</p><p className="font-mono text-[10px] text-fg-2">{j.hadoop_job_id ?? j.id}</p></td>
                    <td><EngineBadge engine={j.engine} /></td>
                    <td><StatusBadge status={j.status} /></td>
                    <td className="w-40">{j.status === 'running' ? <div className="space-y-1"><ProgressBar value={(j.progress.map + j.progress.reduce) / 2} /><p className="text-[10px] text-fg-2">map {j.progress.map}% · reduce {j.progress.reduce}%</p></div> : <span className="text-xs text-fg-2">map {j.progress.map}% · reduce {j.progress.reduce}%</span>}</td>
                    <td className="text-right">{fmtDuration(j.duration_seconds)}</td>
                    <td className="text-right">{fmtNum(j.results?.records)}</td>
                    <td className="text-xs text-fg-2">{fmtDate(j.created_at, true)}</td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={15} total={d.total} onChange={setPage} />
          </>)}
        </QueryState>
      </Card>
      {launch && <LaunchModal def={launch} onClose={() => setLaunch(null)} onStarted={(id) => { setLaunch(null); setOpen(id) }} />}
      {open && <JobDetail id={open} onClose={() => setOpen(null)} />}
    </>
  )
}

function LaunchModal({ def, onClose, onStarted }: { def: JobDef; onClose: () => void; onStarted: (id: string) => void }) {
  const toast = useToast()
  const qc = useQueryClient()
  const [engine, setEngine] = useState('auto')
  const [selected, setSelected] = useState<string[]>([])
  const ds = useQuery({ queryKey: ['datasets-ready', def.input_category], queryFn: () => api.get<Paged<Dataset>>('/datasets', { status: 'ready', page_size: 100 }) })
  const cats = Array.isArray(def.input_category) ? def.input_category : [def.input_category]
  const eligible = (ds.data?.items ?? []).filter((d) => cats.includes(d.category))
  const start = useMutation({
    mutationFn: () => api.post<Job>('/jobs', { job_type: def.job_type, dataset_ids: selected, engine }),
    onSuccess: (j) => { toast.success('Job submitted', `${j.name} on ${j.engine === 'hadoop' ? 'Hadoop/YARN' : 'local runner'}`); qc.invalidateQueries({ queryKey: ['jobs'] }); onStarted(j.id) },
    onError: (e) => toast.error('Could not start job', errorMessage(e)),
  })
  return (
    <Modal open onClose={onClose} title={`Run ${def.name}`} footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button loading={start.isPending} onClick={() => start.mutate()} icon={<Play className="h-4 w-4" />}>Submit job</Button></>}>
      <div className="space-y-4 text-sm">
        <p className="text-fg-2">{def.description}</p>
        <Field label="Execution engine" htmlFor="eng" hint="Auto uses Hadoop when HDFS and YARN are reachable, otherwise the labelled local runner.">
          <Select id="eng" value={engine} onChange={(e) => setEngine(e.target.value)}><option value="auto">Auto</option><option value="hadoop">Hadoop / YARN (fail if unavailable)</option><option value="local">Local streaming runner (not distributed)</option></Select>
        </Field>
        <fieldset>
          <legend className="mb-2 text-xs font-medium text-fg-2">Input datasets ({cats.join(', ')}) — none selected = all eligible</legend>
          {ds.isLoading ? <LoadingBlock rows={2} /> : eligible.length === 0 ? <p className="text-xs text-warning">No ready {cats.join('/')} datasets. Ingest one first.</p> : (
            <ul className="space-y-1.5">{eligible.map((d) => (
              <li key={d.id}><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={selected.includes(d.id)} onChange={(e) => setSelected((s) => e.target.checked ? [...s, d.id] : s.filter((x) => x !== d.id))} />{d.name} <span className="text-xs text-fg-2">{fmtNum(d.record_count)} records</span></label></li>
            ))}</ul>
          )}
        </fieldset>
      </div>
    </Modal>
  )
}

function JobDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['job', id], queryFn: () => api.get<Job>(`/jobs/${id}`), refetchInterval: (qq) => (['queued', 'running'].includes(qq.state.data?.status ?? '') ? 2000 : false) })
  const [rtype, setRtype] = useState('')
  const [key, setKey] = useState('')
  const [rpage, setRpage] = useState(1)
  const res = useQuery({ queryKey: ['job-results', id, rtype, key, rpage], queryFn: () => api.get<any>(`/jobs/${id}/results`, { record_type: rtype, key, page: rpage, page_size: 25 }), enabled: q.data?.status === 'succeeded' })
  const cancel = useMutation({ mutationFn: () => api.post(`/jobs/${id}/cancel`), onSuccess: () => { toast.info('Cancellation requested'); qc.invalidateQueries({ queryKey: ['job', id] }) }, onError: (e) => toast.error('Cancel failed', errorMessage(e)) })
  const retry = useMutation({ mutationFn: () => api.post<Job>(`/jobs/${id}/retry`), onSuccess: (j) => { toast.success('Job resubmitted', j.name); qc.invalidateQueries({ queryKey: ['jobs'] }); onClose() }, onError: (e) => toast.error('Retry failed', errorMessage(e)) })
  const j = q.data
  return (
    <Modal open onClose={onClose} title={j?.name ?? 'Job'} wide
      footer={j && can('jobs:execute') ? <>
        {['queued', 'running'].includes(j.status) && <Button variant="danger" icon={<Square className="h-4 w-4" />} loading={cancel.isPending} onClick={() => cancel.mutate()}>Cancel job</Button>}
        {['failed', 'cancelled'].includes(j.status) && <Button icon={<RotateCcw className="h-4 w-4" />} loading={retry.isPending} onClick={() => retry.mutate()}>Retry</Button>}
      </> : undefined}>
      {!j ? <LoadingBlock /> : (
        <div className="space-y-5 text-sm">
          <div className="flex flex-wrap items-center gap-2"><StatusBadge status={j.status} /><EngineBadge engine={j.engine} /><span className="text-xs text-fg-2">{j.engine_reason}</span></div>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {[['Hadoop job id', <span className="font-mono text-xs">{j.hadoop_job_id ?? '—'}</span>], ['Duration', fmtDuration(j.duration_seconds)], ['Submitted by', j.created_by_name ?? '—'], ['Started', fmtDate(j.started_at, true)]].map(([k, v], i) => (
              <div key={i}><p className="text-[11px] text-fg-2">{k}</p><div className="mt-0.5 font-medium">{v}</div></div>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><p className="mb-1 text-xs text-fg-2">Map {j.progress.map}%</p><ProgressBar value={j.progress.map} /></div>
            <div><p className="mb-1 text-xs text-fg-2">Reduce {j.progress.reduce}%</p><ProgressBar value={j.progress.reduce} /></div>
          </div>
          {j.tracking_url && <a href={j.tracking_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-primary-2 hover:underline">Open in YARN UI <ExternalLink className="h-3 w-3" /></a>}
          {j.error && <p className="rounded-lg bg-critical/10 p-3 text-xs text-critical">{j.error}</p>}
          <div className="text-xs"><p className="text-fg-2">Inputs</p><ul className="mt-1">{j.input_datasets.map((d) => <li key={d.id}>{d.name} · {fmtNum(d.records)} records</li>)}</ul>
            {j.output_location && <p className="mt-2 text-fg-2">Output <span className="break-all font-mono text-fg">{j.output_location}</span></p>}</div>
          {j.counters && Object.keys(j.counters).length > 0 && (
            <div><p className="mb-2 text-xs font-medium text-fg-2">Counters</p>
              <div className="grid grid-cols-2 gap-x-6 gap-y-1 rounded-lg bg-surface-2 p-3 text-xs md:grid-cols-3">{Object.entries(j.counters).map(([k, v]) => <div key={k} className="flex justify-between gap-2"><span className="truncate text-fg-2" title={k}>{k}</span><span className="font-mono">{fmtNum(v)}</span></div>)}</div></div>
          )}
          {j.status === 'succeeded' && (
            <div>
              <p className="mb-2 text-xs font-medium text-fg-2">Output records ({fmtNum(j.results?.records)})</p>
              <div className="mb-2 flex gap-2">
                <Select aria-label="Record type" value={rtype} onChange={(e) => { setRtype(e.target.value); setRpage(1) }} className="h-8 w-auto text-xs"><option value="">All types</option>{res.data?.record_types.map((t: string) => <option key={t}>{t}</option>)}</Select>
                <Input aria-label="Filter by key" placeholder="Filter key…" value={key} onChange={(e) => { setKey(e.target.value); setRpage(1) }} className="h-8 max-w-[220px] text-xs" />
              </div>
              {res.data && (<>
                <div className="max-h-64 overflow-auto rounded-lg border border-line font-mono text-[11px]">
                  {res.data.items.map((r: any, i: number) => <div key={i} className="border-b border-line px-2 py-1"><span className="text-primary-2">{r.record_type}</span>  <span>{r.key}</span>  <span className="text-fg-2">{JSON.stringify(r.values)}</span></div>)}
                </div>
                <Pagination page={rpage} pageSize={25} total={res.data.total} onChange={setRpage} />
              </>)}
            </div>
          )}
          {j.logs && j.logs.length > 0 && (
            <div><p className="mb-2 text-xs font-medium text-fg-2">Execution log</p>
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap log-console rounded-lg p-3 font-mono text-[11px]">{j.logs.slice(-200).join('\n')}</pre></div>
          )}
        </div>
      )}
    </Modal>
  )
}
