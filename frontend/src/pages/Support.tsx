import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import clsx from 'clsx'
import { LifeBuoy, Plus, Send } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtRelative } from '../lib/format'
import { Badge, Button, Card, EmptyState, Field, Input, LoadingBlock, Modal, PageHeader, Pagination, QueryState, Select, StatusBadge, Table, Textarea, Toggle } from '../components/ui'
import { useToast } from '../components/ui/toast'

const CATEGORIES = { technical_issue: 'Technical issue', question: 'Question', feedback: 'Feedback', data_request: 'Data request', bug: 'Bug report', account: 'Account' }
const PRIORITIES = ['low', 'medium', 'high', 'urgent'] as const
const STATUSES = ['open', 'in_progress', 'waiting', 'resolved', 'closed'] as const
const PRIORITY_TONE: Record<string, string> = { low: 'neutral', medium: 'info', high: 'warning', urgent: 'critical' }

const ticketSchema = z.object({
  subject: z.string().min(5, 'At least 5 characters').max(150),
  category: z.enum(Object.keys(CATEGORIES) as [keyof typeof CATEGORIES]),
  priority: z.enum(PRIORITIES),
  description: z.string().min(10, 'Please describe the issue (10+ characters)').max(5000),
})

export default function Support() {
  const { can } = useAuth()
  const staff = can('support:manage')
  const [status, setStatus] = useState('')
  const [mine, setMine] = useState(false)
  const [page, setPage] = useState(1)
  const [create, setCreate] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const list = useQuery({ queryKey: ['tickets', status, mine, page], queryFn: () => api.get<any>('/support/tickets', { status, mine: mine || undefined, page, page_size: 20 }) })
  const c = list.data?.counts ?? {}
  return (
    <>
      <PageHeader title="Support Center" description={staff ? 'Manage support tickets from analysts and administrators.' : 'Ask a question, report a problem or request data. Replies arrive as notifications.'}
        actions={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreate(true)}>New ticket</Button>} />
      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-5">
        {STATUSES.map((s) => (
          <button key={s} onClick={() => { setStatus(status === s ? '' : s); setPage(1) }} className={clsx('card p-3 text-left transition-colors', status === s && 'ring-2 ring-primary')}>
            <p className="text-[11px] capitalize text-fg-2">{s.replace('_', ' ')}</p><p className="text-xl font-semibold">{c[s] ?? 0}</p>
          </button>
        ))}
      </div>
      <Card title="Tickets" actions={staff ? <Toggle checked={mine} onChange={(v) => { setMine(v); setPage(1) }} label="Only mine" /> : undefined}>
        <QueryState query={list} empty={(d: any) => d.items.length === 0 && <EmptyState icon={<LifeBuoy className="h-5 w-5" />} title="No tickets" description="Create one if you need help." />}>
          {(d: any) => (<>
            <Table>
              <thead><tr><th>#</th><th>Subject</th><th>Category</th><th>Priority</th><th>Status</th>{staff && <th>Requester</th>}<th>Assigned</th><th>Updated</th></tr></thead>
              <tbody>{d.items.map((t: any) => (
                <tr key={t.id} className="cursor-pointer" onClick={() => setOpen(t.id)}>
                  <td className="text-xs text-fg-2">{t.number}</td><td className="max-w-[320px] truncate font-medium">{t.subject}</td>
                  <td className="text-xs">{CATEGORIES[t.category as keyof typeof CATEGORIES]}</td><td><Badge tone={PRIORITY_TONE[t.priority]} className="capitalize">{t.priority}</Badge></td>
                  <td><StatusBadge status={t.status} /></td>{staff && <td className="text-xs">{t.created_by_name}</td>}<td className="text-xs text-fg-2">{t.assigned_to_name ?? '—'}</td>
                  <td className="text-xs text-fg-2">{fmtRelative(t.updated_at)}</td>
                </tr>
              ))}</tbody>
            </Table>
            <Pagination page={page} pageSize={20} total={d.total} onChange={setPage} />
          </>)}
        </QueryState>
      </Card>
      {create && <CreateTicket onClose={() => setCreate(false)} onCreated={(id) => { setCreate(false); setOpen(id) }} />}
      {open && <TicketDetail id={open} onClose={() => setOpen(null)} />}
    </>
  )
}

function CreateTicket({ onClose, onCreated }: { onClose: () => void; onCreated: (id: string) => void }) {
  const toast = useToast()
  const qc = useQueryClient()
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(ticketSchema), defaultValues: { subject: '', category: 'question' as const, priority: 'medium' as const, description: '' } })
  const create = useMutation({ mutationFn: (v: z.infer<typeof ticketSchema>) => api.post<any>('/support/tickets', v), onSuccess: (t) => { toast.success(`Ticket #${t.number} created`); qc.invalidateQueries({ queryKey: ['tickets'] }); onCreated(t.id) }, onError: (e) => toast.error('Could not create ticket', errorMessage(e)) })
  const submit = handleSubmit((v) => create.mutate(v))
  return (
    <Modal open onClose={onClose} title="New support ticket" footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button loading={create.isPending} onClick={submit}>Submit ticket</Button></>}>
      <form className="space-y-4" onSubmit={submit} noValidate>
        <Field label="Subject" htmlFor="tk-s" required error={errors.subject?.message}><Input id="tk-s" invalid={!!errors.subject} {...register('subject')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Category" htmlFor="tk-c"><Select id="tk-c" {...register('category')}>{Object.entries(CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          <Field label="Priority" htmlFor="tk-p"><Select id="tk-p" {...register('priority')}>{PRIORITIES.map((p) => <option key={p}>{p}</option>)}</Select></Field>
        </div>
        <Field label="Description" htmlFor="tk-d" required error={errors.description?.message}><Textarea id="tk-d" rows={6} invalid={!!errors.description} {...register('description')} /></Field>
      </form>
    </Modal>
  )
}

function TicketDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { can } = useAuth()
  const staff = can('support:manage')
  const toast = useToast()
  const qc = useQueryClient()
  const [body, setBody] = useState('')
  const [internal, setInternal] = useState(false)
  const t = useQuery({ queryKey: ['ticket', id], queryFn: () => api.get<any>(`/support/tickets/${id}`) })
  const admins = useQuery({ queryKey: ['admins'], queryFn: () => api.get<any>('/users', { role: 'ADMIN', page_size: 100 }), enabled: staff })
  const refresh = () => { qc.invalidateQueries({ queryKey: ['ticket', id] }); qc.invalidateQueries({ queryKey: ['tickets'] }) }
  const reply = useMutation({ mutationFn: () => api.post(`/support/tickets/${id}/messages`, { body, internal }), onSuccess: () => { setBody(''); setInternal(false); refresh() }, onError: (e) => toast.error('Could not send', errorMessage(e)) })
  const update = useMutation({ mutationFn: (patch: any) => api.patch(`/support/tickets/${id}`, patch), onSuccess: () => { toast.success('Ticket updated'); refresh() }, onError: (e) => toast.error('Update failed', errorMessage(e)) })
  const d = t.data
  return (
    <Modal open onClose={onClose} title={d ? `#${d.number} · ${d.subject}` : 'Ticket'} wide>
      {!d ? <LoadingBlock /> : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
          <div className="space-y-4 md:col-span-2">
            <div className="rounded-lg bg-surface-2 p-4 text-sm"><p className="mb-1 text-xs text-fg-2">{d.created_by_name} · {fmtDate(d.created_at, true)}</p><p className="whitespace-pre-wrap">{d.description}</p></div>
            {d.messages.map((m: any, i: number) => (
              <div key={i} className={clsx('rounded-lg p-4 text-sm', m.internal ? 'border border-dashed border-warning/60 bg-warning/5' : m.staff ? 'bg-primary/10' : 'bg-surface-2')}>
                <p className="mb-1 text-xs text-fg-2">{m.author_name}{m.staff && ' (support)'} · {fmtDate(m.at, true)}{m.internal && <Badge tone="warning" className="ml-2">internal note</Badge>}</p>
                <p className="whitespace-pre-wrap">{m.body}</p>
              </div>
            ))}
            {d.status !== 'closed' ? (
              <div className="space-y-2">
                <Textarea aria-label="Reply" value={body} onChange={(e) => setBody(e.target.value)} placeholder="Write a reply…" />
                <div className="flex items-center justify-between">
                  {staff ? <Toggle checked={internal} onChange={setInternal} label="Internal note (hidden from requester)" /> : <span />}
                  <Button icon={<Send className="h-4 w-4" />} disabled={!body.trim()} loading={reply.isPending} onClick={() => reply.mutate()}>Send</Button>
                </div>
              </div>
            ) : <p className="text-xs text-fg-2">This ticket is closed.</p>}
          </div>
          <div className="space-y-4 text-sm">
            <div><p className="text-[11px] text-fg-2">Status</p><StatusBadge status={d.status} /></div>
            <div><p className="text-[11px] text-fg-2">Category</p>{CATEGORIES[d.category as keyof typeof CATEGORIES]}</div>
            {staff ? (<>
              <Field label="Workflow status" htmlFor="tk-st"><Select id="tk-st" value={d.status} onChange={(e) => update.mutate({ status: e.target.value })}>{STATUSES.map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}</Select></Field>
              <Field label="Priority" htmlFor="tk-pr"><Select id="tk-pr" value={d.priority} onChange={(e) => update.mutate({ priority: e.target.value })}>{PRIORITIES.map((p) => <option key={p}>{p}</option>)}</Select></Field>
              <Field label="Assigned to" htmlFor="tk-as"><Select id="tk-as" value={d.assigned_to ?? ''} onChange={(e) => e.target.value && update.mutate({ assigned_to: e.target.value })}><option value="">Unassigned</option>{admins.data?.items.map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select></Field>
            </>) : (<>
              <div><p className="text-[11px] text-fg-2">Priority</p><Badge tone={PRIORITY_TONE[d.priority]} className="capitalize">{d.priority}</Badge></div>
              <div><p className="text-[11px] text-fg-2">Assigned to</p>{d.assigned_to_name ?? 'Not yet assigned'}</div>
              {d.status === 'closed' ? <Button variant="secondary" size="sm" onClick={() => update.mutate({ status: 'open' })}>Reopen ticket</Button> : <Button variant="secondary" size="sm" onClick={() => update.mutate({ status: 'closed' })}>Close ticket</Button>}
            </>)}
            {d.history?.length > 0 && <div><p className="mb-1 text-[11px] text-fg-2">History</p><ul className="space-y-1 text-xs">{d.history.map((h: any, i: number) => <li key={i}>{fmtDate(h.at, true)} · {h.by}: {h.change}</li>)}</ul></div>}
          </div>
        </div>
      )}
    </Modal>
  )
}
