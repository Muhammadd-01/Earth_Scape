import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { BellRing, CheckCircle2, Eye, FlaskConical, Pencil, Plus, RotateCcw, Trash2 } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtRelative } from '../lib/format'
import type { Alert, Paged } from '../lib/types'
import { useWsListener } from '../lib/ws'
import { StationSelect } from '../components/charts'
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, Modal, PageHeader, Pagination, QueryState, Select, SeverityBadge, StatusBadge, Table, Tabs, Textarea, Toggle } from '../components/ui'
import { useToast } from '../components/ui/toast'

const METRICS: Record<string, string> = { tavg_c: 'Mean temperature (°C)', tmax_c: 'Max temperature (°C)', tmin_c: 'Min temperature (°C)', prcp_mm: 'Precipitation (mm)', humidity_pct: 'Humidity (%)', wind_ms: 'Wind (m/s)', pressure_hpa: 'Pressure (hPa)', anomaly: 'Detected anomaly', job_failure: 'Processing job failure', ingestion_failure: 'Ingestion failure' }
const OPS: Record<string, string> = { gt: '>', gte: '≥', lt: '<', lte: '≤', outside: 'outside range' }
const SEVERITIES = ['info', 'low', 'medium', 'high', 'critical'] as const

export default function Alerts() {
  const [tab, setTab] = useState<'alerts' | 'rules'>('alerts')
  return (
    <>
      <PageHeader title="Alerts & Notifications" description="Threshold, anomaly and system alerts. Repeated triggers are de-duplicated into one alert, and a cooldown applies after resolution." />
      <Tabs tabs={[{ id: 'alerts', label: 'Alerts' }, { id: 'rules', label: 'Alert rules' }]} value={tab} onChange={setTab} />
      {tab === 'alerts' ? <AlertList /> : <Rules />}
    </>
  )
}

function AlertList() {
  const qc = useQueryClient()
  const [status, setStatus] = useState('open')
  const [severity, setSeverity] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<string | null>(null)
  const list = useQuery({ queryKey: ['alerts', status, severity, q, page], queryFn: () => api.get<Paged<Alert> & { counts: Record<string, number> }>('/alerts', { status, severity, q, page, page_size: 20 }) })
  useWsListener((m) => { if (m.channel === 'notifications') qc.invalidateQueries({ queryKey: ['alerts'] }) }, [])
  const c = list.data?.counts ?? {}
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {(['open', 'acknowledged', 'resolved', ''] as const).map((s) => (
          <Button key={s || 'all'} size="sm" variant={status === s ? 'primary' : 'secondary'} onClick={() => { setStatus(s); setPage(1) }}>
            {s ? s[0].toUpperCase() + s.slice(1) : 'All'}{s && c[s] !== undefined && <span className="ml-1 opacity-80">({c[s]})</span>}
          </Button>
        ))}
        <Select aria-label="Severity" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1) }} className="ml-auto h-8 w-auto text-xs"><option value="">All severities</option>{SEVERITIES.map((s) => <option key={s}>{s}</option>)}</Select>
        <Input aria-label="Search alerts" placeholder="Search title…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} className="h-8 max-w-[220px] text-xs" />
      </div>
      <QueryState query={list} empty={(d) => d.items.length === 0 && <EmptyState icon={<BellRing className="h-5 w-5" />} title="No alerts" description="Nothing matches this view." />}>
        {(d) => (<>
          <Table>
            <thead><tr><th>#</th><th>Alert</th><th>Category</th><th>Severity</th><th>Status</th><th className="text-right">Occurrences</th><th>Last seen</th></tr></thead>
            <tbody>{d.items.map((a) => (
              <tr key={a.id} className="cursor-pointer" onClick={() => setOpen(a.id)}>
                <td className="text-xs text-fg-2">{a.number}</td>
                <td className="max-w-[380px]"><p className="truncate font-medium">{a.title}</p><p className="truncate text-[11px] text-fg-2">{a.description}</p>{a.simulated && <Badge tone="warning" className="mt-1">from simulated data</Badge>}</td>
                <td className="text-xs capitalize">{a.category.replace('_', ' ')}</td>
                <td><SeverityBadge severity={a.severity} /></td><td><StatusBadge status={a.status} /></td>
                <td className="text-right">{a.occurrences}</td><td className="text-xs text-fg-2">{fmtRelative(a.last_seen_at ?? a.created_at)}</td>
              </tr>
            ))}</tbody>
          </Table>
          <Pagination page={page} pageSize={20} total={d.total} onChange={setPage} />
        </>)}
      </QueryState>
      {open && <AlertDetail id={open} rows={list.data?.items ?? []} onClose={() => setOpen(null)} />}
    </Card>
  )
}

function AlertDetail({ id, rows, onClose }: { id: string; rows: Alert[]; onClose: () => void }) {
  const toast = useToast()
  const qc = useQueryClient()
  const [note, setNote] = useState('')
  const a = rows.find((r) => r.id === id)
  const act = useMutation({
    mutationFn: (action: string) => api.post<Alert>(`/alerts/${id}/action`, { action, note: note || undefined }),
    onSuccess: (r) => { toast.success(`Alert ${r.status}`); qc.invalidateQueries({ queryKey: ['alerts'] }); qc.invalidateQueries({ queryKey: ['overview'] }); onClose() },
    onError: (e) => toast.error('Action failed', errorMessage(e)),
  })
  if (!a) return null
  return (
    <Modal open onClose={onClose} title={`Alert #${a.number}`} footer={<>
      {a.status === 'open' && <Button variant="secondary" icon={<Eye className="h-4 w-4" />} loading={act.isPending} onClick={() => act.mutate('acknowledge')}>Acknowledge</Button>}
      {a.status !== 'resolved' && <Button icon={<CheckCircle2 className="h-4 w-4" />} loading={act.isPending} onClick={() => act.mutate('resolve')}>Resolve</Button>}
      {a.status === 'resolved' && <Button variant="secondary" icon={<RotateCcw className="h-4 w-4" />} loading={act.isPending} onClick={() => act.mutate('reopen')}>Reopen</Button>}
    </>}>
      <div className="space-y-4 text-sm">
        <div className="flex flex-wrap gap-2"><SeverityBadge severity={a.severity} /><StatusBadge status={a.status} />{a.simulated && <Badge tone="warning">simulated source</Badge>}</div>
        <p className="font-medium">{a.title}</p>
        <p className="text-fg-2">{a.description}</p>
        <div className="grid grid-cols-2 gap-3 text-xs">
          <p><span className="text-fg-2">First seen</span><br />{fmtDate(a.created_at, true)}</p>
          <p><span className="text-fg-2">Last seen</span><br />{fmtDate(a.last_seen_at, true)} ({a.occurrences}×)</p>
          {a.trigger_value !== undefined && a.trigger_value !== null && <p><span className="text-fg-2">Trigger value</span><br />{String(a.trigger_value)}</p>}
          {a.threshold !== undefined && a.threshold !== null && <p><span className="text-fg-2">Threshold</span><br />{typeof a.threshold === 'object' ? JSON.stringify(a.threshold) : String(a.threshold)}</p>}
        </div>
        {a.history && a.history.length > 0 && <ul className="space-y-1 rounded-lg bg-surface-2 p-3 text-xs">{a.history.map((h, i) => <li key={i}>{fmtDate(h.at, true)} · <b>{h.by}</b> {h.action}{h.note && `: ${h.note}`}</li>)}</ul>}
        <Field label="Note (optional)" htmlFor="al-note"><Textarea id="al-note" value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      </div>
    </Modal>
  )
}

const ruleSchema = z.object({
  name: z.string().min(3, 'At least 3 characters').max(120),
  description: z.string().max(500),
  metric: z.string(),
  operator: z.enum(['gt', 'gte', 'lt', 'lte', 'outside']),
  threshold: z.string(),
  threshold_high: z.string(),
  station_id: z.string(),
  severity: z.enum(SEVERITIES),
  min_anomaly_severity: z.enum(SEVERITIES),
  cooldown_minutes: z.coerce.number().int().min(0).max(10080),
  scope: z.enum(['global', 'personal']),
}).superRefine((v, ctx) => {
  const numeric = !['anomaly', 'job_failure', 'ingestion_failure'].includes(v.metric)
  if (numeric && (v.threshold === '' || Number.isNaN(+v.threshold))) ctx.addIssue({ code: 'custom', path: ['threshold'], message: 'A numeric threshold is required' })
  if (numeric && v.operator === 'outside' && (v.threshold_high === '' || +v.threshold_high <= +v.threshold)) ctx.addIssue({ code: 'custom', path: ['threshold_high'], message: 'Upper bound must be greater than the lower bound' })
})
type RuleForm = z.input<typeof ruleSchema>

function Rules() {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const rules = useQuery({ queryKey: ['alert-rules'], queryFn: () => api.get<any[]>('/alerts/rules') })
  const [edit, setEdit] = useState<any | null>(null)
  const [del, setDel] = useState<any | null>(null)
  const toggle = useMutation({ mutationFn: (r: any) => api.put(`/alerts/rules/${r.id}`, { ...strip(r), enabled: !r.enabled }), onSuccess: () => qc.invalidateQueries({ queryKey: ['alert-rules'] }), onError: (e) => toast.error('Update failed', errorMessage(e)) })
  const remove = useMutation({ mutationFn: (id: string) => api.del(`/alerts/rules/${id}`), onSuccess: () => { toast.success('Rule deleted'); setDel(null); qc.invalidateQueries({ queryKey: ['alert-rules'] }) }, onError: (e) => toast.error('Delete failed', errorMessage(e)) })
  const test = useMutation({ mutationFn: (id: string) => api.post<any>(`/alerts/rules/${id}/test`), onSuccess: (r) => r.evaluated ? toast.info(r.would_trigger ? 'Rule would trigger' : 'Rule would not trigger', `Latest observation: ${JSON.stringify(r.observation)}`) : toast.info('Not evaluated', r.reason) })
  return (
    <Card title="Alert rules" subtitle={can('alerts:configure') ? 'Global rules apply to everyone; personal rules notify only their owner.' : 'You can create personal rules; global rules are managed by administrators.'}
      actions={<Button size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setEdit({})}>New rule</Button>}>
      <QueryState query={rules} empty={(d) => d.length === 0 && <EmptyState title="No rules" />}>
        {(d) => (
          <Table>
            <thead><tr><th>Rule</th><th>Condition</th><th>Scope</th><th>Severity</th><th>Cooldown</th><th>Enabled</th><th /></tr></thead>
            <tbody>{d.map((r) => (
              <tr key={r.id}>
                <td className="max-w-[260px]"><p className="truncate font-medium">{r.name}</p><p className="truncate text-[11px] text-fg-2">{r.description}</p></td>
                <td className="text-xs">{METRICS[r.metric] ?? r.metric}{r.threshold != null && ` ${OPS[r.operator]} ${r.threshold}${r.operator === 'outside' ? `–${r.threshold_high}` : ''}`}{r.metric === 'anomaly' && ` ≥ ${r.min_anomaly_severity}`}{r.station_id && <span className="text-fg-2"> · {r.station_id}</span>}</td>
                <td><Badge tone={r.scope === 'global' ? 'primary' : 'neutral'}>{r.scope}</Badge></td>
                <td><SeverityBadge severity={r.severity} /></td><td className="text-xs">{r.cooldown_minutes} min</td>
                <td><Toggle checked={r.enabled} disabled={!r.editable} onChange={() => toggle.mutate(r)} label="" /></td>
                <td className="whitespace-nowrap">
                  <Button variant="ghost" size="sm" aria-label="Test rule" onClick={() => test.mutate(r.id)}><FlaskConical className="h-3.5 w-3.5" /></Button>
                  {r.editable && <><Button variant="ghost" size="sm" aria-label="Edit rule" onClick={() => setEdit(r)}><Pencil className="h-3.5 w-3.5" /></Button>
                    <Button variant="ghost" size="sm" aria-label="Delete rule" onClick={() => setDel(r)}><Trash2 className="h-3.5 w-3.5" /></Button></>}
                </td>
              </tr>
            ))}</tbody>
          </Table>
        )}
      </QueryState>
      {edit && <RuleEditor rule={edit} onClose={() => setEdit(null)} />}
      <ConfirmDialog open={!!del} title="Delete rule?" danger confirmLabel="Delete" loading={remove.isPending} message={<>Delete <b>{del?.name}</b>? Existing alerts remain.</>} onClose={() => setDel(null)} onConfirm={() => del && remove.mutate(del.id)} />
    </Card>
  )
}

function strip(r: any) {
  const { id, created_at, updated_at, owner_id, owner_name, editable, last_triggered_at, ...rest } = r
  void id; void created_at; void updated_at; void owner_id; void owner_name; void editable; void last_triggered_at
  return rest
}

function RuleEditor({ rule, onClose }: { rule: any; onClose: () => void }) {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const isNew = !rule.id
  const { register, handleSubmit, watch, setValue, formState: { errors } } = useForm<RuleForm>({
    resolver: zodResolver(ruleSchema),
    defaultValues: {
      name: rule.name ?? '', description: rule.description ?? '', metric: rule.metric ?? 'tmax_c', operator: rule.operator ?? 'gt',
      threshold: rule.threshold != null ? String(rule.threshold) : '', threshold_high: rule.threshold_high != null ? String(rule.threshold_high) : '',
      station_id: rule.station_id ?? '', severity: rule.severity ?? 'medium', min_anomaly_severity: rule.min_anomaly_severity ?? 'high',
      cooldown_minutes: rule.cooldown_minutes ?? 60, scope: rule.scope ?? (can('alerts:configure') ? 'global' : 'personal'),
    },
  })
  const metric = watch('metric')
  const op = watch('operator')
  const numeric = !['anomaly', 'job_failure', 'ingestion_failure'].includes(metric)
  const save = useMutation({
    mutationFn: (v: any) => {
      const body = { ...v, threshold: numeric ? +v.threshold : null, threshold_high: numeric && v.operator === 'outside' ? +v.threshold_high : null, station_id: v.station_id || null, enabled: rule.enabled ?? true }
      return isNew ? api.post('/alerts/rules', body) : api.put(`/alerts/rules/${rule.id}`, body)
    },
    onSuccess: () => { toast.success(isNew ? 'Rule created' : 'Rule updated'); qc.invalidateQueries({ queryKey: ['alert-rules'] }); onClose() },
    onError: (e) => toast.error('Could not save rule', errorMessage(e)),
  })
  return (
    <Modal open onClose={onClose} title={isNew ? 'New alert rule' : 'Edit alert rule'} footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button loading={save.isPending} onClick={handleSubmit((v) => save.mutate(v))}>Save rule</Button></>}>
      <form className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))} noValidate>
        <Field label="Name" htmlFor="r-name" required error={errors.name?.message}><Input id="r-name" invalid={!!errors.name} {...register('name')} /></Field>
        <Field label="Description" htmlFor="r-desc"><Input id="r-desc" {...register('description')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Metric" htmlFor="r-metric"><Select id="r-metric" {...register('metric')}>{Object.entries(METRICS).filter(([k]) => can('alerts:configure') || !['job_failure', 'ingestion_failure'].includes(k)).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          {numeric ? <Field label="Operator" htmlFor="r-op"><Select id="r-op" {...register('operator')}>{Object.entries(OPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
            : metric === 'anomaly' ? <Field label="Minimum anomaly severity" htmlFor="r-ms"><Select id="r-ms" {...register('min_anomaly_severity')}>{SEVERITIES.map((s) => <option key={s}>{s}</option>)}</Select></Field> : <div />}
        </div>
        {numeric && (
          <div className="grid grid-cols-2 gap-3">
            <Field label={op === 'outside' ? 'Lower bound' : 'Threshold'} htmlFor="r-th" required error={errors.threshold?.message}><Input id="r-th" type="number" step="any" invalid={!!errors.threshold} {...register('threshold')} /></Field>
            {op === 'outside' && <Field label="Upper bound" htmlFor="r-th2" required error={errors.threshold_high?.message}><Input id="r-th2" type="number" step="any" invalid={!!errors.threshold_high} {...register('threshold_high')} /></Field>}
          </div>
        )}
        <Field label="Station (optional)" htmlFor="r-st"><StationSelect id="r-st" value={watch('station_id')} onChange={(v) => setValue('station_id', v)} className="w-full" /></Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Severity" htmlFor="r-sev"><Select id="r-sev" {...register('severity')}>{SEVERITIES.map((s) => <option key={s}>{s}</option>)}</Select></Field>
          <Field label="Cooldown (min)" htmlFor="r-cd" error={errors.cooldown_minutes?.message}><Input id="r-cd" type="number" min={0} {...register('cooldown_minutes')} /></Field>
          <Field label="Scope" htmlFor="r-scope"><Select id="r-scope" disabled={!can('alerts:configure')} {...register('scope')}><option value="personal">Personal</option><option value="global">Global</option></Select></Field>
        </div>
      </form>
    </Modal>
  )
}
