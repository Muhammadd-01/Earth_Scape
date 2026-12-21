import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FileBarChart, FileText, Trash2 } from 'lucide-react'
import { api, downloadFile, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtBytes, fmtDate } from '../lib/format'
import { StationSelect } from '../components/charts'
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, PageHeader, QueryState, Select, Table } from '../components/ui'
import { useToast } from '../components/ui/toast'

const RESTRICTED = ['processing', 'ingestion']

export default function Reports() {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const types = useQuery({ queryKey: ['report-types'], queryFn: () => api.get<{ type: string; name: string }[]>('/reports/types') })
  const list = useQuery({ queryKey: ['reports'], queryFn: () => api.get<{ items: any[]; total: number }>('/reports', { page_size: 50 }) })
  const [type, setType] = useState('climate_trends')
  const [format, setFormat] = useState('pdf')
  const [title, setTitle] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [station, setStation] = useState('')
  const [del, setDel] = useState<any | null>(null)
  const gen = useMutation({
    mutationFn: () => api.post<any>('/reports', { report_type: type, format, title: title || undefined, start: start || undefined, end: end || undefined, station_ids: station ? [station] : [] }),
    onSuccess: (r) => { toast.success('Report generated', r.title); qc.invalidateQueries({ queryKey: ['reports'] }); downloadFile(`/reports/${r.id}/download`).catch(() => undefined) },
    onError: (e) => toast.error('Report failed', errorMessage(e)),
  })
  const remove = useMutation({ mutationFn: (id: string) => api.del(`/reports/${id}`), onSuccess: () => { toast.success('Report deleted'); setDel(null); qc.invalidateQueries({ queryKey: ['reports'] }) } })
  const available = (types.data ?? []).filter((t) => can('monitoring:read') || !RESTRICTED.includes(t.type))
  return (
    <>
      <PageHeader title="Reports" description="Generate reports from processed results. Each report states its data sources, methodology and limitations, and is archived in HDFS under /earthscape/reports." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {can('reports:create') && (
          <Card title="Generate a report">
            <div className="space-y-4">
              <Field label="Report type" htmlFor="rp-type"><Select id="rp-type" value={type} onChange={(e) => setType(e.target.value)}>{available.map((t) => <option key={t.type} value={t.type}>{t.name}</option>)}</Select></Field>
              <Field label="Format" htmlFor="rp-fmt"><Select id="rp-fmt" value={format} onChange={(e) => setFormat(e.target.value)}><option value="pdf">PDF (with charts)</option><option value="xlsx">Excel</option><option value="csv">CSV</option><option value="json">JSON</option><option value="parquet">Parquet</option></Select></Field>
              <Field label="Title (optional)" htmlFor="rp-title"><Input id="rp-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={150} /></Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="From" htmlFor="rp-from"><Input id="rp-from" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
                <Field label="To" htmlFor="rp-to"><Input id="rp-to" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
              </div>
              <Field label="Station" htmlFor="rp-st"><StationSelect id="rp-st" value={station} onChange={setStation} className="w-full" /></Field>
              <Button className="w-full" icon={<FileBarChart className="h-4 w-4" />} loading={gen.isPending} onClick={() => gen.mutate()}>Generate & download</Button>
            </div>
          </Card>
        )}
        <Card className={can('reports:create') ? 'xl:col-span-2' : 'xl:col-span-3'} title="Report archive" subtitle={can('monitoring:read') ? 'All reports' : 'Reports you generated'}>
          <QueryState query={list} empty={(d) => d.items.length === 0 && <EmptyState icon={<FileText className="h-5 w-5" />} title="No reports yet" />}>
            {(d) => (
              <Table>
                <thead><tr><th>Report</th><th>Format</th><th className="text-right">Size</th><th>Created</th><th /></tr></thead>
                <tbody>{d.items.map((r) => (
                  <tr key={r.id}>
                    <td className="max-w-[340px]"><p className="truncate font-medium">{r.title}</p><p className="truncate text-[11px] text-fg-2">{r.summary?.slice(0, 2).map((s: string[]) => `${s[0]}: ${s[1]}`).join(' · ')}</p></td>
                    <td><Badge>{r.format.toUpperCase()}</Badge></td><td className="text-right text-fg-2">{fmtBytes(r.size_bytes)}</td>
                    <td className="text-xs text-fg-2">{fmtDate(r.created_at, true)}<br />{r.created_by_name}</td>
                    <td className="whitespace-nowrap">
                      <Button variant="ghost" size="sm" aria-label={`Download ${r.title}`} onClick={() => downloadFile(`/reports/${r.id}/download`).catch((e) => toast.error('Download failed', errorMessage(e)))}><Download className="h-3.5 w-3.5" /></Button>
                      {can('reports:create') && <Button variant="ghost" size="sm" aria-label={`Delete ${r.title}`} onClick={() => setDel(r)}><Trash2 className="h-3.5 w-3.5" /></Button>}
                    </td>
                  </tr>
                ))}</tbody>
              </Table>
            )}
          </QueryState>
        </Card>
      </div>
      <ConfirmDialog open={!!del} title="Delete report?" danger confirmLabel="Delete" loading={remove.isPending} message={<>Delete <b>{del?.title}</b> and its file in HDFS? This cannot be undone.</>} onClose={() => setDel(null)} onConfirm={() => del && remove.mutate(del.id)} />
    </>
  )
}
