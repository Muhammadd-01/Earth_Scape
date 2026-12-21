import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import { Bar, BarChart, Cell, ReferenceLine, XAxis, YAxis } from 'recharts'
import { CalendarClock, Crown, Download, Play, Server, ShieldAlert, Trash2, Wrench, X } from 'lucide-react'
import { api, downloadFile, errorMessage } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { fmtDate, fmtNum, fmtRelative } from '../../lib/format'
import { axisProps, ChartBox, ChartTooltip } from '../charts'
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, Kpi, LoadingBlock, Select, StatusBadge, Table, Textarea } from '../ui'
import { useToast } from '../ui/toast'

// ------------------------------------------------------------------ privacy notice (public)
export interface PrivacyNotice {
  version: string; controller: string; purpose: string; personal_data: string[]; climate_data: string; legal_basis: string
  retention: Record<string, string>; security: string[]; your_rights: string[]; processors: string
}

export function usePrivacyNotice() {
  return useQuery({ queryKey: ['privacy'], queryFn: () => api.get<PrivacyNotice>('/privacy'), staleTime: 10 * 60_000 })
}

export function PrivacyNoticeBody({ n }: { n: PrivacyNotice }) {
  const section = (title: string, body: React.ReactNode) => (
    <section className="space-y-1.5"><h3 className="text-sm font-semibold">{title}</h3><div className="text-sm text-fg-2">{body}</div></section>
  )
  const list = (xs: string[]) => <ul className="list-disc space-y-1 pl-5">{xs.map((x) => <li key={x}>{x}</li>)}</ul>
  return (
    <div className="space-y-5">
      <p className="text-xs text-fg-2">Version {n.version} · Controller: {n.controller}</p>
      {section('Why we hold personal data', n.purpose)}
      {section('What we hold', list(n.personal_data))}
      {section('Climate data', n.climate_data)}
      {section('Legal basis', n.legal_basis)}
      {section('How long we keep it', <Table><tbody>{Object.entries(n.retention).map(([k, v]) => <tr key={k}><td className="capitalize">{k}</td><td className="text-right">{v}</td></tr>)}</tbody></Table>)}
      {section('How it is protected', list(n.security))}
      {section('Your rights', list(n.your_rights))}
      {section('Third parties', n.processors)}
    </div>
  )
}

export function PrivacyPage() {
  const q = usePrivacyNotice()
  return (
    <div className="mx-auto max-w-3xl px-4 py-10">
      <Link to="/register" className="text-sm text-primary-2 hover:underline">← Back</Link>
      <h1 className="mt-4 mb-6 text-2xl font-semibold tracking-tight">Privacy notice</h1>
      <div className="card p-6">{q.isLoading ? <LoadingBlock rows={10} /> : q.data ? <PrivacyNoticeBody n={q.data} /> : <p className="text-sm text-critical">Could not load the privacy notice.</p>}</div>
    </div>
  )
}

// ------------------------------------------------------------------ privacy tab (signed-in user)
export function PrivacyTab() {
  const toast = useToast()
  const { logout } = useAuth()
  const notice = usePrivacyNotice()
  const [open, setOpen] = useState(false)
  const [pw, setPw] = useState('')
  const [phrase, setPhrase] = useState('')
  const exportData = useMutation({ mutationFn: () => downloadFile('/auth/me/export', undefined, 'earthscape-my-data.json'), onSuccess: () => toast.success('Download started', 'A JSON file with every record held about you.'), onError: (e) => toast.error('Export failed', errorMessage(e)) })
  const erase = useMutation({
    mutationFn: () => api.post('/auth/me/erase', { password: pw, confirm: phrase }),
    onSuccess: async () => { toast.success('Account erased'); await logout(); window.location.assign('/login') },
    onError: (e) => toast.error('Could not erase the account', errorMessage(e)),
  })
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
      <Card className="xl:col-span-2" title="Privacy notice" subtitle="What is stored about you, why, for how long and how it is protected">
        {notice.data ? <PrivacyNoticeBody n={notice.data} /> : <LoadingBlock rows={8} />}
      </Card>
      <div className="space-y-6">
        <Card title="Download my data" subtitle="Right of access and portability">
          <p className="mb-4 text-sm text-fg-2">Your profile, sign-in history, sessions, notifications, support tickets, personal alert rules, reports and audit entries as one JSON file. Password hashes and tokens are never included.</p>
          <Button icon={<Download className="h-4 w-4" />} loading={exportData.isPending} onClick={() => exportData.mutate()}>Download my data</Button>
        </Card>
        <Card title="Erase my account" subtitle="Right to erasure — cannot be undone">
          <p className="mb-4 text-sm text-fg-2">Your name, email, sign-in history, sessions, notifications and personal alert rules are deleted. Shared records you created (datasets, jobs, tickets) stay but show "Erased user".</p>
          <Button variant="danger" icon={<Trash2 className="h-4 w-4" />} onClick={() => setOpen(true)}>Erase my account…</Button>
        </Card>
      </div>
      <ConfirmDialog open={open} danger title="Erase your account permanently?" confirmLabel="Erase permanently" loading={erase.isPending}
        onClose={() => setOpen(false)} onConfirm={() => erase.mutate()}
        message={<div className="space-y-3">
          <p>This signs you out and cannot be reversed. An administrator cannot restore the account afterwards.</p>
          <Field label="Your password" htmlFor="er-pw"><Input id="er-pw" type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          <Field label='Type "ERASE MY ACCOUNT"' htmlFor="er-ph"><Input id="er-ph" value={phrase} onChange={(e) => setPhrase(e.target.value)} /></Field>
        </div>} />
    </div>
  )
}

// ------------------------------------------------------------------ maintenance
export interface MaintenanceWindow { id: string; title: string; message: string; starts_at: string; ends_at: string; impact: string; state: 'upcoming' | 'active' | 'completed'; notified_users?: number; created_by?: string }

const IMPACT: Record<string, string> = { full_outage: 'Full outage', degraded: 'Degraded service', read_only: 'Read-only' }

/** Banner announcing upcoming or active maintenance; shown in the app and on the sign-in page. */
export function MaintenanceBanner() {
  const q = useQuery({ queryKey: ['maintenance'], queryFn: () => api.get<MaintenanceWindow[]>('/maintenance'), refetchInterval: 5 * 60_000, retry: false })
  const [hidden, setHidden] = useState<string[]>([])
  const w = (q.data ?? []).find((x) => !hidden.includes(x.id) && (x.state === 'active' || new Date(x.starts_at).getTime() - Date.now() < 7 * 86400_000))
  return (
    <AnimatePresence>
      {w && (
        <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
          <div role="status" className={`flex items-center gap-3 border-b px-4 py-2 text-xs ${w.state === 'active' ? 'border-warning/40 bg-warning/15 text-warning' : 'border-primary/30 bg-primary/10 text-fg'}`}>
            <Wrench className="h-4 w-4 shrink-0" aria-hidden />
            <p className="min-w-0 flex-1"><b>{w.state === 'active' ? 'Maintenance in progress' : 'Scheduled maintenance'}:</b> {w.title} · {fmtDate(w.starts_at, true)} – {fmtDate(w.ends_at, true)} · {IMPACT[w.impact] ?? w.impact}. <span className="text-fg-2">{w.message}</span></p>
            <button aria-label="Dismiss" className="rounded p-1 hover:bg-surface-2" onClick={() => setHidden((h) => [...h, w.id])}><X className="h-3.5 w-3.5" /></button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

const local = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)

export function MaintenanceAdmin() {
  const toast = useToast()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['maintenance', 'all'], queryFn: () => api.get<MaintenanceWindow[]>('/maintenance', { include_past: true }) })
  const start0 = new Date(Date.now() + 48 * 3600_000); start0.setMinutes(0, 0, 0)
  const [f, setF] = useState({ title: '', message: '', impact: 'degraded', starts_at: local(start0), ends_at: local(new Date(start0.getTime() + 2 * 3600_000)) })
  const create = useMutation({
    mutationFn: () => api.post<MaintenanceWindow>('/maintenance', { ...f, starts_at: new Date(f.starts_at).toISOString(), ends_at: new Date(f.ends_at).toISOString() }),
    onSuccess: (w) => { toast.success('Maintenance announced', `${fmtNum(w.notified_users ?? 0)} users notified`); qc.invalidateQueries({ queryKey: ['maintenance'] }); setF({ ...f, title: '', message: '' }) },
    onError: (e) => toast.error('Could not schedule maintenance', errorMessage(e)),
  })
  const cancel = useMutation({ mutationFn: (id: string) => api.del(`/maintenance/${id}`), onSuccess: () => { toast.success('Maintenance cancelled'); qc.invalidateQueries({ queryKey: ['maintenance'] }) } })
  return (
    <Card title="Scheduled maintenance" subtitle="Announced at least 24 hours ahead: every user is notified now and again one hour before the start">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
          <Field label="Title" htmlFor="mw-t" required><Input id="mw-t" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="HDFS NameNode upgrade" /></Field>
          <Field label="Message to users" htmlFor="mw-m" required><Textarea id="mw-m" value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} placeholder="Uploads and MapReduce jobs are paused; dashboards stay available." /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Starts" htmlFor="mw-s"><Input id="mw-s" type="datetime-local" value={f.starts_at} onChange={(e) => setF({ ...f, starts_at: e.target.value })} /></Field>
            <Field label="Ends" htmlFor="mw-e"><Input id="mw-e" type="datetime-local" value={f.ends_at} onChange={(e) => setF({ ...f, ends_at: e.target.value })} /></Field>
          </div>
          <Field label="Impact" htmlFor="mw-i"><Select id="mw-i" value={f.impact} onChange={(e) => setF({ ...f, impact: e.target.value })}>{Object.entries(IMPACT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          <Button type="submit" icon={<CalendarClock className="h-4 w-4" />} loading={create.isPending} disabled={f.title.length < 3 || f.message.length < 3}>Announce maintenance</Button>
        </form>
        <div>
          {q.isLoading ? <LoadingBlock /> : !q.data?.length ? <EmptyState icon={<Wrench className="h-5 w-5" />} title="No maintenance scheduled" /> : (
            <ul className="space-y-2">{q.data.map((w) => (
              <li key={w.id} className="rounded-lg border border-line bg-surface-2/50 p-3 text-xs">
                <div className="flex items-center justify-between gap-2"><b className="text-sm">{w.title}</b><StatusBadge status={w.state === 'upcoming' ? 'queued' : w.state === 'active' ? 'running' : 'closed'} /></div>
                <p className="mt-1 text-fg-2">{fmtDate(w.starts_at, true)} – {fmtDate(w.ends_at, true)} · {IMPACT[w.impact]} · {fmtNum(w.notified_users ?? 0)} notified</p>
                {w.state === 'upcoming' && <Button className="mt-2" size="sm" variant="ghost" onClick={() => cancel.mutate(w.id)}>Cancel window</Button>}
              </li>
            ))}</ul>
          )}
        </div>
      </div>
    </Card>
  )
}

// ------------------------------------------------------------------ retention
export function RetentionAdmin({ value, onChange }: { value: Record<string, number>; onChange: (k: string, v: number) => void }) {
  const toast = useToast()
  const runs = useQuery({ queryKey: ['retention-runs'], queryFn: () => api.get<any[]>('/admin/retention') })
  const run = useMutation({ mutationFn: () => api.post<{ removed: Record<string, number> }>('/admin/retention/run'), onSuccess: (r) => { toast.success('Retention applied', Object.entries(r.removed).map(([k, v]) => `${k}: ${v}`).join(', ') || 'Nothing expired'); runs.refetch() } })
  const label: Record<string, string> = { login_history_days: 'Sign-in history', audit_logs_days: 'Audit log', system_events_days: 'System events', read_notifications_days: 'Read notifications', closed_tickets_days: 'Closed tickets' }
  return (
    <Card title="Data retention" subtitle="Personal and operational records are deleted after these periods (0 = keep). Applied daily by the leader instance.">
      <div className="space-y-3">
        {Object.entries(label).map(([k, l]) => <Field key={k} label={`${l} (days)`} htmlFor={`rt-${k}`}><Input id={`rt-${k}`} type="number" min={0} max={3650} value={value[k]} onChange={(e) => onChange(k, +e.target.value)} /></Field>)}
        <Button size="sm" variant="secondary" loading={run.isPending} onClick={() => run.mutate()}>Apply saved policy now</Button>
        {runs.data?.[0] && <p className="text-[11px] text-fg-2">Last run {fmtRelative(runs.data[0].at)}: {Object.entries(runs.data[0].removed ?? {}).map(([k, v]) => `${k} ${v}`).join(' · ') || 'nothing expired'}</p>}
      </div>
    </Card>
  )
}

// ------------------------------------------------------------------ availability
interface Availability {
  target_percent: number; measured: boolean; availability_percent?: number; meets_target?: boolean; note: string
  period?: { start: string; end: string; days_measured: number }; expected_periods?: number; down_periods?: number; maintenance_periods_excluded?: number
  incidents?: { start: string; end: string; minutes: number }[]; daily?: { date: string; availability_percent: number | null }[]; bucket_minutes?: number
}

export function AvailabilityPanel() {
  const [days, setDays] = useState(30)
  const q = useQuery({ queryKey: ['availability', days], queryFn: () => api.get<Availability>('/monitoring/availability', { days }), refetchInterval: 60_000 })
  const a = q.data
  if (q.isLoading) return <LoadingBlock rows={6} />
  if (!a?.measured) return <Card title="Availability"><EmptyState title="Not measured yet" description={a?.note} /></Card>
  const pct = a.availability_percent ?? 0
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi index={0} label="Measured availability" value={`${pct.toFixed(2)} %`} icon={<ShieldAlert className="h-4 w-4" />} tone={a.meets_target ? 'primary' : 'critical'} sub={<Badge tone={a.meets_target ? 'success' : 'critical'}>{a.meets_target ? 'meets' : 'below'} the {a.target_percent} % target</Badge>} />
        <Kpi index={1} label="Measurement period" value={`${a.period?.days_measured} days`} icon={<CalendarClock className="h-4 w-4" />} tone="info" sub={`since ${fmtDate(a.period?.start, true)}`} />
        <Kpi index={2} label="Downtime" value={`${fmtNum((a.down_periods ?? 0) * (a.bucket_minutes ?? 5))} min`} icon={<Server className="h-4 w-4" />} tone={a.down_periods ? 'warning' : 'primary'} sub={`${a.incidents?.length ?? 0} incident(s)`} />
        <Kpi index={3} label="Maintenance excluded" value={`${fmtNum((a.maintenance_periods_excluded ?? 0) * (a.bucket_minutes ?? 5))} min`} icon={<Wrench className="h-4 w-4" />} tone="info" sub="announced windows only" />
      </div>
      <Card title="Daily availability" subtitle={a.note} actions={<Select aria-label="Period" className="h-8 w-auto text-xs" value={days} onChange={(e) => setDays(+e.target.value)}><option value={7}>7 days</option><option value={30}>30 days</option></Select>}>
        <ChartBox height={220}>
          <BarChart data={a.daily}><XAxis dataKey="date" {...axisProps} tickFormatter={(d) => d.slice(5)} /><YAxis {...axisProps} domain={[Math.min(95, ...(a.daily ?? []).map((d) => d.availability_percent ?? 100))]} unit="%" />
            <ChartTooltip formatter={(v: any) => [`${Number(v).toFixed(2)} %`, 'Availability']} />
            <ReferenceLine y={a.target_percent} stroke="var(--es-warning)" strokeDasharray="4 3" label={{ value: `${a.target_percent}% target`, fill: 'var(--es-warning)', fontSize: 10, position: 'insideTopRight' }} />
            <Bar dataKey="availability_percent" radius={[4, 4, 0, 0]}>{(a.daily ?? []).map((d) => <Cell key={d.date} fill={(d.availability_percent ?? 0) >= a.target_percent ? 'var(--es-s1)' : 'var(--es-critical)'} />)}</Bar>
          </BarChart>
        </ChartBox>
      </Card>
      <Card title="Incidents" subtitle={`Periods of ${a.bucket_minutes} minutes in which no instance recorded a health snapshot`}>
        {!a.incidents?.length ? <EmptyState title="No downtime recorded in this period" /> : (
          <Table><thead><tr><th>Start</th><th>End</th><th className="text-right">Duration</th></tr></thead>
            <tbody>{a.incidents.slice().reverse().map((i) => <tr key={i.start}><td>{fmtDate(i.start, true)}</td><td>{fmtDate(i.end, true)}</td><td className="text-right">{i.minutes} min</td></tr>)}</tbody></Table>
        )}
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ cluster
export function ClusterPanel() {
  const q = useQuery({ queryKey: ['instances'], queryFn: () => api.get<any>('/monitoring/instances'), refetchInterval: 10_000 })
  return (
    <Card title="Backend instances" subtitle="Instances behind the load balancer. The leader runs the Kafka consumer, scheduled backups, model refresh and retention; others serve API traffic and take over if it stops.">
      {q.isLoading ? <LoadingBlock /> : (
        <Table><thead><tr><th>Instance</th><th>URL</th><th>Status</th><th>Role</th><th>Started</th><th>Last heartbeat</th></tr></thead>
          <tbody>{q.data?.instances.map((i: any) => (
            <tr key={i.id}>
              <td className="font-mono text-xs">{i.id}{i.id === q.data.this_instance && <Badge tone="info" className="ml-2">serving this page</Badge>}</td>
              <td className="font-mono text-xs text-fg-2">{i.url}</td>
              <td><StatusBadge status={i.alive ? 'up' : 'down'} /></td>
              <td>{i.id === q.data.leader && i.alive ? <Badge tone="primary"><Crown className="h-3 w-3" />leader</Badge> : <span className="text-xs text-fg-2">{i.alive ? 'follower' : '—'}</span>}</td>
              <td className="text-xs">{fmtDate(i.started_at, true)}</td><td className="text-xs">{fmtRelative(i.last_seen)}</td>
            </tr>
          ))}</tbody></Table>
      )}
    </Card>
  )
}

// ------------------------------------------------------------------ ML schedule
export function MlSchedulePanel() {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['ml-schedule'], queryFn: () => api.get<any>('/ml/schedule'), refetchInterval: 30_000 })
  const run = useMutation({ mutationFn: () => api.post('/ml/schedule/run', undefined, { force: true }), onSuccess: () => { toast.success('Refresh started', 'Every model is retrained and checked against its champion.'); setTimeout(() => qc.invalidateQueries({ queryKey: ['ml-schedule'] }), 4000) }, onError: (e) => toast.error('Could not start refresh', errorMessage(e)) })
  const c = q.data?.config
  return (
    <Card title="Scheduled model refresh" subtitle={q.data?.rule}
      actions={can('ml:manage') && <Button size="sm" icon={<Play className="h-3.5 w-3.5" />} loading={run.isPending} onClick={() => run.mutate()}>Refresh all now</Button>}>
      {q.isLoading ? <LoadingBlock /> : (<>
        <p className="mb-3 text-xs text-fg-2">{c?.enabled ? <>Enabled: checked hourly on the leader instance; a model is retrained when new observations arrive or it is older than <b>{c.interval_days} days</b>.</> : 'Disabled in system settings.'}</p>
        {!q.data?.runs.length ? <EmptyState title="No scheduled refresh has run yet" /> : (
          <Table><thead><tr><th>When</th><th>Model</th><th>Trigger</th><th className="text-right">Champion RMSE</th><th className="text-right">Challenger RMSE</th><th>Decision</th></tr></thead>
            <tbody>{q.data.runs.map((r: any) => (
              <tr key={r.id}><td className="text-xs">{fmtDate(r.at, true)}</td><td className="text-xs">{r.model_type} · <span className="font-mono">{r.scope}</span></td><td className="text-xs text-fg-2">{r.trigger}</td>
                <td className="text-right">{r.champion_rmse?.toFixed(3) ?? '—'}</td><td className="text-right">{r.challenger_rmse?.toFixed(3) ?? '—'}</td>
                <td className="text-xs" title={r.reason}>{r.promoted ? <Badge tone="success">promoted v{r.challenger_version}</Badge> : <Badge tone="warning">kept v{r.champion_version ?? '—'}</Badge>} <span className="text-fg-2">{r.reason}</span></td></tr>
            ))}</tbody></Table>
        )}
      </>)}
    </Card>
  )
}
