import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Archive, Database, RotateCcw, Save, ShieldCheck } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtBytes, fmtDate, fmtNum } from '../lib/format'
import { useTheme } from '../lib/theme'
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, LoadingBlock, PageHeader, Select, StatusBadge, Table, Tabs, Toggle } from '../components/ui'
import { useToast } from '../components/ui/toast'
import { passwordSchema } from './Auth'
import { MaintenanceAdmin, PrivacyTab, RetentionAdmin } from '../components/compliance'

export default function SettingsPage() {
  const { can } = useAuth()
  const [tab, setTab] = useState<'profile' | 'security' | 'notifications' | 'privacy' | 'system' | 'backups'>('profile')
  const tabs = [{ id: 'profile' as const, label: 'Profile' }, { id: 'security' as const, label: 'Security' }, { id: 'notifications' as const, label: 'Notifications' }, { id: 'privacy' as const, label: 'Privacy' },
    ...(can('settings:manage') ? [{ id: 'system' as const, label: 'System' }] : []), ...(can('backups:manage') ? [{ id: 'backups' as const, label: 'Backup & restore' }] : [])]
  return (
    <>
      <PageHeader title="Settings" description="Your profile, security and notification preferences, plus platform configuration for administrators." />
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === 'profile' && <Profile />}
      {tab === 'security' && <Security />}
      {tab === 'notifications' && <Notifications />}
      {tab === 'privacy' && <PrivacyTab />}
      {tab === 'system' && <SystemSettings />}
      {tab === 'backups' && <Backups />}
    </>
  )
}

const profileSchema = z.object({ full_name: z.string().min(2, 'At least 2 characters').max(100), organization: z.string().max(120), job_title: z.string().max(120) })

function Profile() {
  const { user, setUser } = useAuth()
  const { theme, toggle } = useTheme()
  const toast = useToast()
  const { register, handleSubmit, formState: { errors, isDirty } } = useForm({ resolver: zodResolver(profileSchema), values: { full_name: user?.full_name ?? '', organization: user?.organization ?? '', job_title: user?.job_title ?? '' } })
  const save = useMutation({ mutationFn: (v: any) => api.patch<any>('/auth/me', v), onSuccess: (u) => { setUser(u); toast.success('Profile saved') }, onError: (e) => toast.error('Could not save', errorMessage(e)) })
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
      <Card className="xl:col-span-2" title="Profile">
        <form className="grid grid-cols-1 gap-4 md:grid-cols-2" onSubmit={handleSubmit((v) => save.mutate(v))} noValidate>
          <Field label="Full name" htmlFor="p-name" required error={errors.full_name?.message}><Input id="p-name" invalid={!!errors.full_name} {...register('full_name')} /></Field>
          <Field label="Email" htmlFor="p-email" hint="Contact an administrator to change your email"><Input id="p-email" value={user?.email} disabled /></Field>
          <Field label="Organization" htmlFor="p-org"><Input id="p-org" {...register('organization')} /></Field>
          <Field label="Job title" htmlFor="p-job"><Input id="p-job" {...register('job_title')} /></Field>
          <div className="md:col-span-2"><Button type="submit" icon={<Save className="h-4 w-4" />} disabled={!isDirty} loading={save.isPending}>Save profile</Button></div>
        </form>
      </Card>
      <Card title="Appearance & account">
        <div className="space-y-4 text-sm">
          <Toggle checked={theme === 'light'} onChange={toggle} label="Light theme" />
          <p><span className="text-fg-2">Role:</span> <Badge tone="primary">{user?.role}</Badge></p>
          <p><span className="text-fg-2">Member since:</span> {fmtDate(user?.created_at)}</p>
          <p className="text-xs text-fg-2">{user?.permissions.length} permissions granted by your role.</p>
        </div>
      </Card>
    </div>
  )
}

const pwSchema = z.object({ current_password: z.string().min(1, 'Required'), new_password: passwordSchema, confirm: z.string() }).refine((v) => v.new_password === v.confirm, { path: ['confirm'], message: 'Passwords do not match' })

function Security() {
  const toast = useToast()
  const { register, handleSubmit, reset, formState: { errors } } = useForm({ resolver: zodResolver(pwSchema), defaultValues: { current_password: '', new_password: '', confirm: '' } })
  const change = useMutation({ mutationFn: (v: any) => api.post('/auth/change-password', { current_password: v.current_password, new_password: v.new_password }), onSuccess: () => { toast.success('Password changed', 'Other sessions were signed out.'); reset() }, onError: (e) => toast.error('Could not change password', errorMessage(e)) })
  const history = useQuery({ queryKey: ['login-history'], queryFn: () => api.get<any[]>('/auth/login-history', { limit: 30 }) })
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: () => api.get<any[]>('/auth/sessions') })
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
      <Card title="Change password">
        <form className="space-y-4" onSubmit={handleSubmit((v) => change.mutate(v))} noValidate>
          <Field label="Current password" htmlFor="s-cur" error={errors.current_password?.message}><Input id="s-cur" type="password" autoComplete="current-password" invalid={!!errors.current_password} {...register('current_password')} /></Field>
          <Field label="New password" htmlFor="s-new" error={errors.new_password?.message} hint="10+ characters with upper, lower, digit and symbol"><Input id="s-new" type="password" autoComplete="new-password" invalid={!!errors.new_password} {...register('new_password')} /></Field>
          <Field label="Confirm new password" htmlFor="s-conf" error={errors.confirm?.message}><Input id="s-conf" type="password" autoComplete="new-password" invalid={!!errors.confirm} {...register('confirm')} /></Field>
          <Button type="submit" loading={change.isPending}>Update password</Button>
        </form>
      </Card>
      <Card title="Active sessions" subtitle="Devices signed in with a refresh token">
        {sessions.isLoading ? <LoadingBlock /> : (
          <ul className="space-y-2 text-xs">{sessions.data?.map((s) => (
            <li key={s.id} className="rounded-lg bg-surface-2 p-3"><p className="flex items-center justify-between"><span className="truncate">{s.user_agent ?? 'Unknown device'}</span>{s.current && <Badge tone="success">this device</Badge>}</p>
              <p className="mt-1 text-fg-2">{s.ip} · started {fmtDate(s.created_at, true)} · expires {fmtDate(s.expires_at)}</p></li>
          ))}</ul>
        )}
      </Card>
      <Card title="Sign-in history">
        {history.isLoading ? <LoadingBlock /> : (
          <ul className="max-h-96 space-y-1 overflow-y-auto text-xs">{history.data?.map((h) => (
            <li key={h.id} className="flex items-center justify-between gap-2 rounded bg-surface-2 px-2 py-1.5"><span>{fmtDate(h.at, true)}</span><span className="truncate text-fg-2">{h.ip}</span>{h.success ? <Badge tone="success">success</Badge> : <Badge tone="critical">{h.reason?.replace('_', ' ')}</Badge>}</li>
          ))}</ul>
        )}
      </Card>
    </div>
  )
}

function Notifications() {
  const { user, setUser } = useAuth()
  const toast = useToast()
  const n = user?.preferences?.notifications ?? {}
  const [inApp, setInApp] = useState(n.in_app ?? true)
  const [minSev, setMinSev] = useState(n.min_severity ?? 'low')
  const [muted, setMuted] = useState<string[]>(n.muted_categories ?? [])
  const save = useMutation({ mutationFn: () => api.patch<any>('/auth/me', { preferences: { notifications: { in_app: inApp, min_severity: minSev, muted_categories: muted } } }), onSuccess: (u) => { setUser(u); toast.success('Notification preferences saved') }, onError: (e) => toast.error('Could not save', errorMessage(e)) })
  const cats = ['threshold', 'anomaly', 'system', 'support', 'stream']
  return (
    <Card title="Notification preferences" className="max-w-2xl">
      <div className="space-y-5 text-sm">
        <Toggle checked={inApp} onChange={setInApp} label="Show in-app notifications" />
        <Field label="Minimum severity" htmlFor="n-sev"><Select id="n-sev" value={minSev} onChange={(e) => setMinSev(e.target.value)} className="max-w-xs">{['info', 'low', 'medium', 'high', 'critical'].map((s) => <option key={s}>{s}</option>)}</Select></Field>
        <fieldset><legend className="mb-2 text-xs font-medium text-fg-2">Muted categories</legend>
          <div className="flex flex-wrap gap-4">{cats.map((c) => <label key={c} className="flex items-center gap-2 capitalize"><input type="checkbox" checked={muted.includes(c)} onChange={(e) => setMuted((m) => e.target.checked ? [...m, c] : m.filter((x) => x !== c))} />{c}</label>)}</div></fieldset>
        <Button icon={<Save className="h-4 w-4" />} loading={save.isPending} onClick={() => save.mutate()}>Save preferences</Button>
      </div>
    </Card>
  )
}

function SystemSettings() {
  const toast = useToast()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['system-settings'], queryFn: () => api.get<any>('/admin/settings') })
  const [s, setS] = useState<any>(null)
  useEffect(() => { if (q.data) setS(structuredClone(q.data)) }, [q.data])
  const save = useMutation({
    mutationFn: () => { const { storage, kafka, ...editable } = s; void storage; void kafka; return api.put('/admin/settings', editable) },
    onSuccess: () => { toast.success('System settings saved'); qc.invalidateQueries({ queryKey: ['system-settings'] }); qc.invalidateQueries({ queryKey: ['cluster'] }) },
    onError: (e) => toast.error('Could not save settings', errorMessage(e)),
  })
  if (!s) return <LoadingBlock rows={8} />
  const set = (sec: string, key: string, v: any) => setS({ ...s, [sec]: { ...s[sec], [key]: v } })
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card title="Processing">
          <div className="space-y-4">
            <Field label="MapReduce engine" htmlFor="ss-eng" hint="Auto prefers Hadoop/YARN and falls back to the labelled local runner"><Select id="ss-eng" value={s.processing.engine} onChange={(e) => set('processing', 'engine', e.target.value)}><option value="auto">Auto</option><option value="hadoop">Hadoop only</option><option value="local">Local runner only</option></Select></Field>
            <Field label="Reducers per job" htmlFor="ss-red"><Input id="ss-red" type="number" min={1} max={16} value={s.processing.reducers} onChange={(e) => set('processing', 'reducers', +e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Machine learning">
          <div className="space-y-4">
            <Field label="Default forecast horizon (months)" htmlFor="ss-h"><Input id="ss-h" type="number" min={1} max={120} value={s.ml.forecast_horizon_months} onChange={(e) => set('ml', 'forecast_horizon_months', +e.target.value)} /></Field>
            <Field label="Anomaly |z| threshold" htmlFor="ss-z"><Input id="ss-z" type="number" step={0.5} min={2} max={6} value={s.ml.anomaly_z_threshold} onChange={(e) => set('ml', 'anomaly_z_threshold', +e.target.value)} /></Field>
            <Field label="Isolation Forest contamination" htmlFor="ss-c"><Input id="ss-c" type="number" step={0.001} min={0.001} max={0.1} value={s.ml.isolation_forest_contamination} onChange={(e) => set('ml', 'isolation_forest_contamination', +e.target.value)} /></Field>
            <Toggle checked={s.ml_schedule.enabled} onChange={(v) => set('ml_schedule', 'enabled', v)} label="Scheduled model refresh" />
            <Field label="Retrain models older than (days)" htmlFor="ss-rd"><Input id="ss-rd" type="number" min={1} max={90} value={s.ml_schedule.interval_days} onChange={(e) => set('ml_schedule', 'interval_days', +e.target.value)} /></Field>
            <Field label="Promote if RMSE is at most X % worse" htmlFor="ss-rp" hint="Challenger must also beat the seasonal-naive baseline"><Input id="ss-rp" type="number" min={0} max={50} value={s.ml_schedule.max_rmse_increase_pct} onChange={(e) => set('ml_schedule', 'max_rmse_increase_pct', +e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Streaming & alerts">
          <div className="space-y-4">
            <Field label="Simulator interval (s)" htmlFor="ss-si"><Input id="ss-si" type="number" step={0.5} min={0.2} max={60} value={s.streaming.simulator_interval_seconds} onChange={(e) => set('streaming', 'simulator_interval_seconds', +e.target.value)} /></Field>
            <Field label="Simulator anomaly probability" htmlFor="ss-sp"><Input id="ss-sp" type="number" step={0.01} min={0} max={0.5} value={s.streaming.simulator_anomaly_probability} onChange={(e) => set('streaming', 'simulator_anomaly_probability', +e.target.value)} /></Field>
            <Field label="Default alert cooldown (min)" htmlFor="ss-cd"><Input id="ss-cd" type="number" min={0} max={10080} value={s.alerts.default_cooldown_minutes} onChange={(e) => set('alerts', 'default_cooldown_minutes', +e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Backups">
          <div className="space-y-4">
            <Toggle checked={s.backup.enabled} onChange={(v) => set('backup', 'enabled', v)} label="Scheduled encrypted backups" />
            <Field label="Interval (hours)" htmlFor="ss-bi"><Input id="ss-bi" type="number" min={1} max={168} value={s.backup.interval_hours} onChange={(e) => set('backup', 'interval_hours', +e.target.value)} /></Field>
            <Field label="Retention (backups kept)" htmlFor="ss-br"><Input id="ss-br" type="number" min={1} max={90} value={s.backup.retention} onChange={(e) => set('backup', 'retention', +e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Application">
          <div className="space-y-4">
            <Field label="Organization name" htmlFor="ss-org"><Input id="ss-org" value={s.application.organization} onChange={(e) => set('application', 'organization', e.target.value)} /></Field>
          </div>
        </Card>
        <Card title="Infrastructure (read-only)" subtitle="Configured in backend/.env; requires a restart">
          <dl className="space-y-1.5 text-xs">
            {[['Storage backend', s.storage.backend], ['HDFS NameNode', s.storage.hdfs_url], ['HDFS root', s.storage.hdfs_root], ['Max upload', `${s.storage.max_upload_mb} MB`], ['Kafka', s.kafka.enabled ? s.kafka.bootstrap : 'disabled'], ['Kafka topic', s.kafka.topic]].map(([k, v]) => <div key={k} className="flex justify-between gap-2"><dt className="text-fg-2">{k}</dt><dd className="truncate font-mono">{v}</dd></div>)}
          </dl>
        </Card>
        <RetentionAdmin value={s.retention} onChange={(k, v) => set('retention', k, v)} />
      </div>
      <Button icon={<Save className="h-4 w-4" />} loading={save.isPending} onClick={() => save.mutate()}>Save system settings</Button>
      <MaintenanceAdmin />
    </div>
  )
}

function Backups() {
  const toast = useToast()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['backups'], queryFn: () => api.get<any[]>('/admin/backups') })
  const [restore, setRestore] = useState<any | null>(null)
  const create = useMutation({ mutationFn: () => api.post<any>('/admin/backups'), onSuccess: (b) => { toast.success('Backup created', `${fmtNum(b.documents)} documents, ${fmtBytes(b.bytes)}`); qc.invalidateQueries({ queryKey: ['backups'] }) }, onError: (e) => toast.error('Backup failed', errorMessage(e)) })
  const verify = useMutation({ mutationFn: (id: string) => api.post<any>(`/admin/backups/${id}/verify`), onSuccess: (r) => r.ok ? toast.success('Backup verified', 'All checksums match and the archive decrypts.') : toast.error('Backup verification failed', r.problems.join('; ')), onError: (e) => toast.error('Verification failed', errorMessage(e)) })
  const doRestore = useMutation({ mutationFn: (id: string) => api.post<any>(`/admin/backups/${id}/restore`, { confirm: true }), onSuccess: (r) => { toast.success('Restore complete', `${Object.keys(r.restored ?? {}).length} collections restored`); setRestore(null) }, onError: (e) => toast.error('Restore failed', errorMessage(e)) })
  return (
    <Card title="Encrypted backups" subtitle="MongoDB collections exported as gzip JSONL, encrypted with Fernet (AES-128 + HMAC), with a SHA-256 manifest, copied to HDFS /earthscape/backups"
      actions={<Button size="sm" icon={<Archive className="h-3.5 w-3.5" />} loading={create.isPending} onClick={() => create.mutate()}>Back up now</Button>}>
      {q.isLoading ? <LoadingBlock /> : q.data?.length === 0 ? <EmptyState icon={<Database className="h-5 w-5" />} title="No backups yet" /> : (
        <Table><thead><tr><th>Created</th><th>Trigger</th><th className="text-right">Documents</th><th className="text-right">Size</th><th>Location</th><th>Status</th><th /></tr></thead>
          <tbody>{q.data?.map((b) => (
            <tr key={b.id}>
              <td className="text-xs">{fmtDate(b.created_at, true)}</td><td className="text-xs capitalize">{b.trigger}</td><td className="text-right">{fmtNum(b.documents)}</td><td className="text-right">{fmtBytes(b.bytes)}</td>
              <td className="max-w-[260px] truncate font-mono text-[10px] text-fg-2" title={b.storage_copy ?? b.path}>{b.storage_copy ?? b.path}</td><td><StatusBadge status={b.status ?? 'ready'} /></td>
              <td className="whitespace-nowrap">
                <Button variant="ghost" size="sm" icon={<ShieldCheck className="h-3.5 w-3.5" />} onClick={() => verify.mutate(b.id)}>Verify</Button>
                <Button variant="ghost" size="sm" icon={<RotateCcw className="h-3.5 w-3.5" />} onClick={() => setRestore(b)}>Restore</Button>
              </td>
            </tr>
          ))}</tbody></Table>
      )}
      <ConfirmDialog open={!!restore} danger title="Restore this backup?" confirmLabel="Restore and overwrite" loading={doRestore.isPending} onClose={() => setRestore(null)} onConfirm={() => restore && doRestore.mutate(restore.id)}
        message={<>This replaces the current contents of the backed-up collections with the state from <b>{fmtDate(restore?.created_at, true)}</b>. Changes made since then are lost. Create a fresh backup first if unsure.</>} />
    </Card>
  )
}
