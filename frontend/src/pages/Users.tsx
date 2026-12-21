import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { KeyRound, LogOut, Plus, ShieldCheck, Users as UsersIcon, UserX } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtBytes, fmtDate, fmtDuration, fmtNum, fmtRelative } from '../lib/format'
import type { Paged, User } from '../lib/types'
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, Kpi, LoadingBlock, Modal, PageHeader, Pagination, QueryState, Select, StatusBadge, Table, Tabs, Toggle } from '../components/ui'
import { useToast } from '../components/ui/toast'
import { passwordSchema } from './Auth'

export default function UsersPage() {
  const [tab, setTab] = useState<'users' | 'admin' | 'roles'>('users')
  return (
    <>
      <PageHeader title="User Management" description="Administer accounts, roles and sessions. Every change is recorded in the audit log." />
      <Tabs tabs={[{ id: 'users', label: 'Users' }, { id: 'admin', label: 'Platform overview' }, { id: 'roles', label: 'Roles & permissions' }]} value={tab} onChange={setTab} />
      {tab === 'users' && <UserList />}
      {tab === 'admin' && <AdminOverview />}
      {tab === 'roles' && <Roles />}
    </>
  )
}

function UserList() {
  const [q, setQ] = useState('')
  const [role, setRole] = useState('')
  const [active, setActive] = useState('')
  const [page, setPage] = useState(1)
  const [create, setCreate] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const list = useQuery({ queryKey: ['users', q, role, active, page], queryFn: () => api.get<Paged<User>>('/users', { q, role, active, page, page_size: 20 }) })
  return (
    <Card actions={<Button size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setCreate(true)}>Add user</Button>} title="Accounts">
      <div className="mb-4 flex flex-wrap gap-2">
        <Input aria-label="Search users" placeholder="Search name or email" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} className="max-w-xs" />
        <Select aria-label="Role" value={role} onChange={(e) => { setRole(e.target.value); setPage(1) }} className="w-auto"><option value="">All roles</option><option value="ADMIN">Administrator</option><option value="ANALYST">Analyst</option></Select>
        <Select aria-label="Status" value={active} onChange={(e) => { setActive(e.target.value); setPage(1) }} className="w-auto"><option value="">Any status</option><option value="true">Active</option><option value="false">Deactivated</option></Select>
      </div>
      <QueryState query={list} empty={(d) => d.items.length === 0 && <EmptyState icon={<UsersIcon className="h-5 w-5" />} title="No users found" />}>
        {(d) => (<>
          <Table>
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Organization</th><th>Last login</th><th>Created</th></tr></thead>
            <tbody>{d.items.map((u) => (
              <tr key={u.id} className="cursor-pointer" onClick={() => setOpen(u.id)}>
                <td className="font-medium">{u.full_name}</td><td className="text-xs">{u.email}</td>
                <td><Badge tone={u.role === 'ADMIN' ? 'primary' : 'neutral'}>{u.role}</Badge></td>
                <td><StatusBadge status={u.is_active ? 'active' : 'archived'} /></td>
                <td className="text-xs text-fg-2">{u.organization ?? '—'}</td><td className="text-xs text-fg-2">{fmtRelative(u.last_login_at)}</td><td className="text-xs text-fg-2">{fmtDate(u.created_at)}</td>
              </tr>
            ))}</tbody>
          </Table>
          <Pagination page={page} pageSize={20} total={d.total} onChange={setPage} />
        </>)}
      </QueryState>
      {create && <CreateUser onClose={() => setCreate(false)} />}
      {open && <UserDetail id={open} onClose={() => setOpen(null)} />}
    </Card>
  )
}

const createSchema = z.object({
  full_name: z.string().min(2, 'At least 2 characters').max(100),
  email: z.string().email('Enter a valid email'),
  role: z.enum(['ADMIN', 'ANALYST']),
  organization: z.string().max(120),
  job_title: z.string().max(120),
  invite: z.boolean(),
  password: z.string(),
}).superRefine((v, ctx) => {
  if (!v.invite) {
    const r = passwordSchema.safeParse(v.password)
    if (!r.success) ctx.addIssue({ code: 'custom', path: ['password'], message: r.error.issues[0].message })
  }
})

function CreateUser({ onClose }: { onClose: () => void }) {
  const toast = useToast()
  const qc = useQueryClient()
  const { register, handleSubmit, watch, setValue, formState: { errors } } = useForm({ resolver: zodResolver(createSchema), defaultValues: { full_name: '', email: '', role: 'ANALYST' as const, organization: '', job_title: '', invite: true, password: '' } })
  const invite = watch('invite')
  const save = useMutation({
    mutationFn: (v: z.infer<typeof createSchema>) => api.post<User>('/users', { full_name: v.full_name, email: v.email, role: v.role, organization: v.organization || null, job_title: v.job_title || null, password: v.invite ? null : v.password }),
    onSuccess: (u) => { toast.success('User created', invite ? `An invitation link was emailed to ${u.email}` : u.email); qc.invalidateQueries({ queryKey: ['users'] }); onClose() },
    onError: (e) => toast.error('Could not create user', errorMessage(e)),
  })
  const submit = handleSubmit((v) => save.mutate(v))
  return (
    <Modal open onClose={onClose} title="Add user" footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button loading={save.isPending} onClick={submit}>Create user</Button></>}>
      <form className="space-y-4" onSubmit={submit} noValidate>
        <Field label="Full name" htmlFor="u-n" required error={errors.full_name?.message}><Input id="u-n" invalid={!!errors.full_name} {...register('full_name')} /></Field>
        <Field label="Email" htmlFor="u-e" required error={errors.email?.message}><Input id="u-e" type="email" invalid={!!errors.email} {...register('email')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Role" htmlFor="u-r"><Select id="u-r" {...register('role')}><option value="ANALYST">Analyst</option><option value="ADMIN">Administrator</option></Select></Field>
          <Field label="Job title" htmlFor="u-j"><Input id="u-j" {...register('job_title')} /></Field>
        </div>
        <Field label="Organization" htmlFor="u-o"><Input id="u-o" {...register('organization')} /></Field>
        <Toggle checked={invite} onChange={(v) => setValue('invite', v)} label="Email an invitation link instead of setting a password" />
        {!invite && <Field label="Initial password" htmlFor="u-p" required error={errors.password?.message} hint="The user should change it after signing in"><Input id="u-p" type="password" autoComplete="new-password" invalid={!!errors.password} {...register('password')} /></Field>}
      </form>
    </Modal>
  )
}

function UserDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { user: me } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['user', id], queryFn: () => api.get<any>(`/users/${id}`) })
  const [confirm, setConfirm] = useState<null | 'reset' | 'revoke' | 'deactivate' | 'role' | 'erase'>(null)
  const refresh = () => { qc.invalidateQueries({ queryKey: ['user', id] }); qc.invalidateQueries({ queryKey: ['users'] }) }
  const patch = useMutation({ mutationFn: (b: any) => api.patch(`/users/${id}`, b), onSuccess: () => { toast.success('User updated'); setConfirm(null); refresh() }, onError: (e) => { toast.error('Update failed', errorMessage(e)); setConfirm(null) } })
  const reset = useMutation({ mutationFn: () => api.post<any>(`/users/${id}/reset-credentials`), onSuccess: (r) => { toast.success('Credentials reset', r.message); setConfirm(null) }, onError: (e) => toast.error('Reset failed', errorMessage(e)) })
  const revoke = useMutation({ mutationFn: () => api.post<any>(`/users/${id}/revoke-sessions`), onSuccess: (r) => { toast.success(`${r.revoked} session(s) revoked`); setConfirm(null) } })
  const erase = useMutation({ mutationFn: () => api.post<any>(`/users/${id}/erase`), onSuccess: () => { toast.success('Account erased', 'Personal data removed; shared records now show "Erased user".'); setConfirm(null); refresh(); onClose() }, onError: (e) => { toast.error('Could not erase', errorMessage(e)); setConfirm(null) } })
  const u = q.data
  const self = u?.id === me?.id
  return (
    <Modal open onClose={onClose} title={u?.full_name ?? 'User'} wide>
      {!u ? <LoadingBlock /> : (
        <div className="space-y-5 text-sm">
          <div className="flex flex-wrap items-center gap-2"><Badge tone={u.role === 'ADMIN' ? 'primary' : 'neutral'}>{u.role}</Badge><StatusBadge status={u.is_active ? 'active' : 'archived'} /><span className="text-xs text-fg-2">{u.email}</span>{self && <Badge tone="info">you</Badge>}</div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" icon={<ShieldCheck className="h-3.5 w-3.5" />} disabled={self} onClick={() => setConfirm('role')}>{u.role === 'ADMIN' ? 'Change to Analyst' : 'Promote to Administrator'}</Button>
            <Button variant="secondary" size="sm" icon={<KeyRound className="h-3.5 w-3.5" />} onClick={() => setConfirm('reset')}>Reset credentials</Button>
            <Button variant="secondary" size="sm" icon={<LogOut className="h-3.5 w-3.5" />} onClick={() => setConfirm('revoke')}>Revoke sessions</Button>
            {u.is_active ? <Button variant="danger" size="sm" icon={<UserX className="h-3.5 w-3.5" />} disabled={self} onClick={() => setConfirm('deactivate')}>Deactivate</Button>
              : <Button size="sm" disabled={!!u.erased_at} onClick={() => patch.mutate({ is_active: true })}>Reactivate</Button>}
            {!u.erased_at && <Button variant="ghost" size="sm" icon={<UserX className="h-3.5 w-3.5" />} disabled={self} onClick={() => setConfirm('erase')}>Erase personal data</Button>}
          </div>
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <div><p className="mb-2 text-xs font-medium text-fg-2">Recent sign-ins</p>
              <ul className="max-h-60 space-y-1 overflow-y-auto text-xs">{u.logins.map((l: any) => <li key={l.id} className="flex justify-between gap-2 rounded bg-surface-2 px-2 py-1"><span>{fmtDate(l.at, true)}</span><span className="truncate text-fg-2">{l.ip}</span>{l.success ? <Badge tone="success">ok</Badge> : <Badge tone="critical">{l.reason}</Badge>}</li>)}</ul></div>
            <div><p className="mb-2 text-xs font-medium text-fg-2">Recent activity</p>
              <ul className="max-h-60 space-y-1 overflow-y-auto text-xs">{u.activity.length === 0 && <li className="text-fg-2">No recorded actions</li>}{u.activity.map((a: any) => <li key={a.id} className="rounded bg-surface-2 px-2 py-1"><span className="text-fg-2">{fmtDate(a.at, true)}</span> <span className="font-mono">{a.method} {a.path}</span></li>)}</ul></div>
          </div>
        </div>
      )}
      <ConfirmDialog open={confirm === 'reset'} title="Reset credentials?" confirmLabel="Reset" loading={reset.isPending} onClose={() => setConfirm(null)} onConfirm={() => reset.mutate()} message="The current password stops working, all sessions are signed out and a one-time reset link is emailed to the user." />
      <ConfirmDialog open={confirm === 'revoke'} title="Revoke all sessions?" confirmLabel="Revoke" loading={revoke.isPending} onClose={() => setConfirm(null)} onConfirm={() => revoke.mutate()} message="The user will be signed out on every device within 15 minutes." />
      <ConfirmDialog open={confirm === 'deactivate'} title="Deactivate account?" danger confirmLabel="Deactivate" loading={patch.isPending} onClose={() => setConfirm(null)} onConfirm={() => patch.mutate({ is_active: false })} message="The user can no longer sign in and existing sessions are revoked. Their data and history are kept." />
      <ConfirmDialog open={confirm === 'erase'} title="Erase this account's personal data?" danger confirmLabel="Erase permanently" loading={erase.isPending} onClose={() => setConfirm(null)} onConfirm={() => erase.mutate()} message="For a right-to-erasure request. Name, email, sign-in history, sessions, notifications and personal alert rules are deleted and the account is disabled. Shared records keep a reference shown as 'Erased user'. This cannot be undone." />
      <ConfirmDialog open={confirm === 'role'} title="Change role?" confirmLabel="Change role" loading={patch.isPending} onClose={() => setConfirm(null)} onConfirm={() => patch.mutate({ role: u?.role === 'ADMIN' ? 'ANALYST' : 'ADMIN' })} message={u?.role === 'ADMIN' ? 'The user loses all administrative permissions.' : 'The user gains full administrative access, including user management and system settings.'} />
    </Modal>
  )
}

function AdminOverview() {
  const q = useQuery({ queryKey: ['admin-overview'], queryFn: () => api.get<any>('/admin/overview'), refetchInterval: 30000 })
  if (q.isLoading) return <LoadingBlock rows={8} />
  const d = q.data
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Users" value={fmtNum(d.users.total)} icon={<UsersIcon className="h-4 w-4" />} sub={`${d.users.admins} admins · ${d.users.analysts} analysts`} />
        <Kpi label="Active in last 7 days" value={fmtNum(d.users.active_last_7_days)} icon={<UsersIcon className="h-4 w-4" />} tone="info" sub={`${d.users.active} active accounts`} />
        <Kpi label="Active sessions" value={fmtNum(d.users.active_sessions)} icon={<KeyRound className="h-4 w-4" />} />
        <Kpi label="HDFS usage" value={d.storage?.bytes != null ? fmtBytes(d.storage.bytes) : '—'} icon={<ShieldCheck className="h-4 w-4" />} tone="warning" sub={d.storage?.files != null ? `${fmtNum(d.storage.files)} files` : d.storage?.error} />
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card title="Datasets by category">
          <Table><thead><tr><th>Category</th><th className="text-right">Datasets</th><th className="text-right">Records</th><th className="text-right">Size</th></tr></thead>
            <tbody>{d.datasets.map((x: any) => <tr key={x.category}><td className="capitalize">{x.category}</td><td className="text-right">{x.count}</td><td className="text-right">{fmtNum(x.records)}</td><td className="text-right">{fmtBytes(x.bytes)}</td></tr>)}</tbody></Table>
        </Card>
        <Card title="Processing jobs">
          <Table><thead><tr><th>Status</th><th className="text-right">Jobs</th><th className="text-right">Avg duration</th></tr></thead>
            <tbody>{Object.entries(d.jobs).map(([k, v]: [string, any]) => <tr key={k}><td><StatusBadge status={k} /></td><td className="text-right">{v.count}</td><td className="text-right">{fmtDuration(v.avg_duration_s)}</td></tr>)}</tbody></Table>
          {d.failed_jobs.length > 0 && <div className="mt-3 text-xs"><p className="text-fg-2">Recent failures</p>{d.failed_jobs.map((j: any) => <p key={j.id} className="mt-1 truncate text-critical" title={j.error}>{j.name}: {j.error}</p>)}</div>}
        </Card>
        <Card title="Service health">
          <ul className="space-y-2 text-sm">{d.health.map((s: any) => <li key={s.name} className="flex items-center justify-between"><span>{s.name}</span><StatusBadge status={s.status} /></li>)}</ul>
        </Card>
      </div>
      <Card title="Recent administrative activity">
        <Table><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Status</th></tr></thead>
          <tbody>{d.recent_activity.map((a: any) => <tr key={a.id}><td className="text-xs text-fg-2">{fmtDate(a.at, true)}</td><td className="text-xs">{a.user_email}</td><td className="font-mono text-[11px]">{a.method} {a.path}</td><td className="text-xs">{a.status}</td></tr>)}</tbody></Table>
      </Card>
    </div>
  )
}

function Roles() {
  const q = useQuery({ queryKey: ['permissions'], queryFn: () => api.get<Record<string, string[]>>('/admin/permissions') })
  if (q.isLoading) return <LoadingBlock />
  const all = [...new Set(Object.values(q.data ?? {}).flat())].sort()
  return (
    <Card title="Role permission matrix" subtitle="Enforced by the backend on every request; the interface only hides what a role cannot use">
      <Table><thead><tr><th>Permission</th>{Object.keys(q.data ?? {}).map((r) => <th key={r} className="text-center">{r}</th>)}</tr></thead>
        <tbody>{all.map((p) => <tr key={p}><td className="font-mono text-xs">{p}</td>{Object.entries(q.data ?? {}).map(([r, ps]) => <td key={r} className="text-center">{ps.includes(p) ? <span className="text-success">✓</span> : <span className="text-fg-2/40">—</span>}</td>)}</tr>)}</tbody></Table>
    </Card>
  )
}
