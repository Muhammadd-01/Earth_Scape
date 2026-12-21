import { useCallback, useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import clsx from 'clsx'
import { ArrowLeft, CheckCircle2, Download, File as FileIcon, Folder, HardDrive, RefreshCw, ShieldCheck, Trash2, UploadCloud } from 'lucide-react'
import { api, downloadFile, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtBytes, fmtDate, fmtNum, fmtRelative } from '../lib/format'
import type { Dataset, Paged, Profile } from '../lib/types'
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, LoadingBlock, Modal, PageHeader, Pagination, ProgressBar, QueryState, Select, StatusBadge, Table, Tabs, Textarea, Toggle } from '../components/ui'
import { useToast } from '../components/ui/toast'

const CATEGORIES = ['weather', 'sensors', 'satellite', 'emissions', 'other'] as const
const ROLES = ['station_id', 'station_name', 'date', 'year', 'latitude', 'longitude', 'country', 'region', 'elevation_m', 'tavg_c', 'tmax_c', 'tmin_c', 'prcp_mm', 'humidity_pct', 'wind_ms', 'pressure_hpa']
const ACCEPT = '.csv,.tsv,.txt,.json,.ndjson,.jsonl,.xlsx,.xls,.parquet,.geojson,.nc,.nc4,.netcdf,.tif,.tiff'

export default function Ingestion() {
  const { can } = useAuth()
  const [tab, setTab] = useState<'datasets' | 'upload' | 'storage'>('datasets')
  const tabs = [{ id: 'datasets' as const, label: 'Datasets' }, ...(can('datasets:manage') ? [{ id: 'upload' as const, label: 'Upload & validate' }, { id: 'storage' as const, label: 'HDFS browser' }] : [])]
  return (
    <>
      <PageHeader title="Data Ingestion" description="Upload climate datasets, validate and map their columns, and store them in the HDFS raw zone with partitioning and checksum verification." />
      <StorageStatus />
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === 'datasets' && <DatasetList />}
      {tab === 'upload' && <UploadWizard onDone={() => setTab('datasets')} />}
      {tab === 'storage' && <StorageBrowser />}
    </>
  )
}

function StorageStatus() {
  const q = useQuery({ queryKey: ['storage-status'], queryFn: () => api.get<any>('/storage/status'), refetchInterval: 60000 })
  const h = q.data?.health
  if (!h) return null
  return (
    <div className="card mb-5 flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3 text-xs">
      <span className="flex items-center gap-2 text-sm font-medium"><HardDrive className="h-4 w-4 text-primary-2" />{h.description}</span>
      <Badge tone={h.connected ? 'success' : 'critical'}>{h.connected ? 'connected' : 'unreachable'}</Badge>
      {h.distributed ? <span className="text-fg-2">NameNode {h.state} · {h.live_datanodes} live DataNode(s){h.safe_mode && ' · SAFE MODE'}</span> : <Badge tone="warning">local filesystem fallback — not distributed</Badge>}
      {q.data?.usage?.bytes != null && <span className="text-fg-2">/earthscape: {fmtBytes(q.data.usage.bytes)} in {fmtNum(q.data.usage.files)} files</span>}
      {h.error && <span className="text-critical">{h.error}</span>}
    </div>
  )
}

function DatasetList() {
  const { can } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [category, setCategory] = useState('')
  const [sort, setSort] = useState('created_at')
  const [selected, setSelected] = useState<string | null>(null)
  const [toDelete, setToDelete] = useState<Dataset | null>(null)
  const list = useQuery({ queryKey: ['datasets', page, q, category, sort], queryFn: () => api.get<Paged<Dataset>>('/datasets', { page, page_size: 10, q, category, sort }),
    refetchInterval: (qq) => (qq.state.data?.items.some((d) => d.status === 'processing') ? 2000 : false) })
  const del = useMutation({ mutationFn: (id: string) => api.del(`/datasets/${id}`), onSuccess: () => { toast.success('Dataset deleted'); setToDelete(null); qc.invalidateQueries({ queryKey: ['datasets'] }) }, onError: (e) => toast.error('Delete failed', errorMessage(e)) })
  return (
    <Card>
      <div className="mb-4 flex flex-wrap gap-2">
        <Input aria-label="Search datasets" placeholder="Search by name, description or source" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} className="max-w-xs" />
        <Select aria-label="Category" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1) }} className="w-auto"><option value="">All categories</option>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</Select>
        <Select aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value)} className="w-auto"><option value="created_at">Newest</option><option value="name">Name</option><option value="record_count">Records</option><option value="quality_score">Quality</option><option value="file_size">Size</option></Select>
      </div>
      <QueryState query={list} empty={(d) => d.items.length === 0 && <EmptyState title="No datasets found" description={can('datasets:manage') ? 'Upload a dataset to get started.' : 'No datasets have been shared with you yet.'} />}>
        {(d) => (<>
          <Table>
            <thead><tr><th>Name</th><th>Category</th><th>Format</th><th className="text-right">Records</th><th className="text-right">Size</th><th className="text-right">Quality</th><th>Status</th><th>Uploaded</th><th /></tr></thead>
            <tbody>
              {d.items.map((ds) => (
                <tr key={ds.id} className="cursor-pointer" onClick={() => setSelected(ds.id)}>
                  <td className="max-w-[280px]"><p className="truncate font-medium">{ds.name}</p><p className="truncate text-[11px] text-fg-2">{ds.source || ds.original_filename}</p></td>
                  <td className="capitalize">{ds.category}</td><td className="uppercase text-fg-2">{ds.file_format}</td>
                  <td className="text-right">{fmtNum(ds.record_count)}</td><td className="text-right text-fg-2">{fmtBytes(ds.file_size)}</td>
                  <td className="text-right">{ds.quality_score != null ? `${ds.quality_score.toFixed(1)}` : '—'}</td>
                  <td>{ds.status === 'processing' ? <div className="w-28"><ProgressBar value={ds.ingestion?.progress ?? 0} /><p className="mt-1 text-[10px] text-fg-2">{ds.ingestion?.stage}</p></div> : <StatusBadge status={ds.status} />}</td>
                  <td className="text-xs text-fg-2">{fmtRelative(ds.created_at)}</td>
                  <td onClick={(e) => e.stopPropagation()}>{can('datasets:manage') && <Button variant="ghost" size="sm" aria-label={`Delete ${ds.name}`} onClick={() => setToDelete(ds)}><Trash2 className="h-3.5 w-3.5" /></Button>}</td>
                </tr>
              ))}
            </tbody>
          </Table>
          <Pagination page={page} pageSize={10} total={d.total} onChange={setPage} />
        </>)}
      </QueryState>
      {selected && <DatasetDetail id={selected} onClose={() => setSelected(null)} />}
      <ConfirmDialog open={!!toDelete} title="Delete dataset?" danger confirmLabel="Delete dataset" loading={del.isPending} onClose={() => setToDelete(null)} onConfirm={() => toDelete && del.mutate(toDelete.id)}
        message={<>This removes <b>{toDelete?.name}</b>, its {fmtNum(toDelete?.observations_loaded ?? toDelete?.record_count)} observations and its files in HDFS. This cannot be undone.</>} />
    </Card>
  )
}

function DatasetDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { can } = useAuth()
  const toast = useToast()
  const q = useQuery({ queryKey: ['dataset', id], queryFn: () => api.get<Dataset>(`/datasets/${id}`), refetchInterval: (qq) => (qq.state.data?.status === 'processing' ? 2000 : false) })
  const preview = useQuery({ queryKey: ['dataset-preview', id], queryFn: () => api.get<{ rows: Record<string, unknown>[]; source: string }>(`/datasets/${id}/preview`, { limit: 20 }) })
  const verify = useMutation({ mutationFn: () => api.post<any>(`/datasets/${id}/verify`), onSuccess: (r) => r.ok ? toast.success('Integrity verified', `SHA-256 matches for ${r.path}`) : toast.error('Checksum mismatch', `expected ${r.expected?.slice(0, 12)}… got ${r.actual?.slice(0, 12)}…`), onError: (e) => toast.error('Verification failed', errorMessage(e)) })
  const ds = q.data
  return (
    <Modal open onClose={onClose} title={ds?.name ?? 'Dataset'} wide>
      {!ds ? <LoadingBlock /> : (
        <div className="space-y-5 text-sm">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {[['Status', <StatusBadge key="status" status={ds.status} />], ['Records', fmtNum(ds.record_count)], ['Observations loaded', fmtNum(ds.observations_loaded)], ['Dropped rows', fmtNum(ds.records_dropped)],
              ['Quality score', ds.quality_score?.toFixed(1) ?? '—'], ['Format', ds.file_format.toUpperCase()], ['Temporal coverage', ds.temporal_coverage ? `${fmtDate(ds.temporal_coverage.start)} – ${fmtDate(ds.temporal_coverage.end)}` : '—'],
              ['Geographic coverage', ds.geographic_coverage ? `${ds.geographic_coverage.points} locations` : '—']].map(([k, v], i) => (
              <div key={i}><p className="text-[11px] text-fg-2">{k}</p><div className="mt-0.5 font-medium">{v}</div></div>
            ))}
          </div>
          {ds.is_simulated && <Badge tone="warning">Marked as simulated data</Badge>}
          {ds.description && <p className="text-fg-2">{ds.description}</p>}
          {ds.status === 'processing' && <div><ProgressBar value={ds.ingestion?.progress ?? 0} /><p className="mt-1 text-xs text-fg-2">{ds.ingestion?.message}</p></div>}
          {ds.ingestion?.error && <p className="rounded-lg bg-critical/10 p-3 text-xs text-critical">{ds.ingestion.error}</p>}
          {ds.storage && (
            <div className="rounded-lg bg-surface-2 p-3 text-xs">
              <p className="font-medium">Storage · {ds.storage.backend.toUpperCase()}</p>
              <p className="mt-1 break-all font-mono text-fg-2">{ds.storage.original}</p>
              <p className="mt-1 text-fg-2">{ds.storage.normalized_parts.length} partitions under <span className="font-mono">{ds.storage.location}</span></p>
              {ds.checksum_sha256 && <p className="mt-1 break-all font-mono text-fg-2">sha256 {ds.checksum_sha256}</p>}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            {can('data:export') && ds.status === 'ready' && (['csv', 'parquet', 'xlsx', 'json'] as const).map((f) => (
              <Button key={f} variant="secondary" size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => downloadFile(`/datasets/${id}/export`, { format: f }).catch((e) => toast.error('Export failed', errorMessage(e)))}>{f.toUpperCase()}</Button>
            ))}
            {can('datasets:manage') && ds.status === 'ready' && <Button variant="secondary" size="sm" icon={<ShieldCheck className="h-3.5 w-3.5" />} loading={verify.isPending} onClick={() => verify.mutate()}>Verify checksum</Button>}
          </div>
          {ds.profile?.columns && (
            <div>
              <p className="mb-2 text-xs font-medium text-fg-2">Column profile</p>
              <Table><thead><tr><th>Column</th><th>Type</th><th className="text-right">Missing</th><th className="text-right">Min</th><th className="text-right">Mean</th><th className="text-right">Max</th></tr></thead>
                <tbody>{ds.profile.columns.map((c) => <tr key={c.name}><td className="font-mono text-xs">{c.name}</td><td className="text-xs text-fg-2">{c.dtype}</td><td className="text-right">{fmtNum(c.missing)}</td><td className="text-right">{fmtNum(c.min, 2)}</td><td className="text-right">{fmtNum(c.mean, 2)}</td><td className="text-right">{fmtNum(c.max, 2)}</td></tr>)}</tbody></Table>
            </div>
          )}
          <div>
            <p className="mb-2 text-xs font-medium text-fg-2">Data preview {preview.data?.source && `(${preview.data.source})`}</p>
            {preview.data && <PreviewTable rows={preview.data.rows} />}
          </div>
          {ds.ingestion?.log && ds.ingestion.log.length > 0 && (
            <div><p className="mb-2 text-xs font-medium text-fg-2">Ingestion log</p>
              <ol className="max-h-40 space-y-1 overflow-y-auto rounded-lg bg-surface-2 p-3 font-mono text-[11px]">{ds.ingestion.log.map((l, i) => <li key={i}><span className="text-fg-2">{new Date(l.at).toLocaleTimeString()}</span> [{l.stage}] {l.message}</li>)}</ol></div>
          )}
        </div>
      )}
    </Modal>
  )
}

function PreviewTable({ rows }: { rows: Record<string, unknown>[] }) {
  if (!rows.length) return <p className="text-xs text-fg-2">No rows</p>
  const cols = Object.keys(rows[0])
  return (
    <div className="max-h-72 overflow-auto rounded-lg border border-line">
      <table className="w-full text-xs"><thead className="sticky top-0 bg-surface-2"><tr>{cols.map((c) => <th key={c} className="whitespace-nowrap px-2 py-1.5 text-left font-medium text-fg-2">{c}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-line">{cols.map((c) => <td key={c} className="whitespace-nowrap px-2 py-1">{r[c] === null || r[c] === undefined ? <span className="text-fg-2/60">null</span> : String(r[c])}</td>)}</tr>)}</tbody></table>
    </div>
  )
}

const commitSchema = z.object({
  name: z.string().min(2, 'At least 2 characters').max(150),
  description: z.string().max(2000),
  source: z.string().max(300),
  category: z.enum(CATEGORIES),
  temperature_unit: z.enum(['C', 'F', 'K']),
})

function UploadWizard({ onDone }: { onDone: () => void }) {
  const toast = useToast()
  const qc = useQueryClient()
  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>('weather')
  const [file, setFile] = useState<File | null>(null)
  const [drag, setDrag] = useState(false)
  const [uploadPct, setUploadPct] = useState(0)
  const [staged, setStaged] = useState<Dataset | null>(null)
  const [mapping, setMapping] = useState<Record<string, string>>({})
  const [opts, setOpts] = useState({ drop_duplicates: true, drop_invalid_timestamps: true, drop_invalid_coordinates: true, flag_outliers: true, load_observations: true, is_simulated: false })
  const [uploadError, setUploadError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const form = useForm({ resolver: zodResolver(commitSchema), defaultValues: { name: '', description: '', source: '', category: 'weather' as const, temperature_unit: 'C' as const } })

  const upload = useCallback((f: File) => {
    setUploadError('')
    setFile(f)
    const fd = new FormData()
    fd.append('file', f)
    fd.append('category', category)
    // XHR gives upload progress; fetch does not.
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/datasets/upload')
    import('../lib/api').then(({ tokenStore }) => {
      const t = tokenStore.get()
      if (t) xhr.setRequestHeader('Authorization', `Bearer ${t}`)
      xhr.upload.onprogress = (e) => e.lengthComputable && setUploadPct((e.loaded / e.total) * 100)
      xhr.onload = () => {
        let body: any = {}
        try { body = JSON.parse(xhr.responseText) } catch { /* empty */ }
        if (xhr.status >= 200 && xhr.status < 300) {
          setStaged(body)
          setMapping(body.profile.suggested_mapping)
          form.reset({ name: body.name, description: '', source: '', category: body.category, temperature_unit: 'C' })
          setStep(2)
        } else setUploadError(body.detail || `Upload failed (${xhr.status})`)
        setUploadPct(0)
      }
      xhr.onerror = () => { setUploadError('Network error during upload'); setUploadPct(0) }
      xhr.send(fd)
    })
  }, [category, form])

  const commit = useMutation({
    mutationFn: (v: z.infer<typeof commitSchema>) => api.post<Dataset>(`/datasets/${staged!.id}/commit`, { ...v, column_mapping: mapping, ...opts }),
    onSuccess: () => { toast.success('Ingestion started', 'Writing to HDFS and loading observations…'); qc.invalidateQueries({ queryKey: ['datasets'] }); setStep(3) },
    onError: (e) => toast.error('Could not start ingestion', errorMessage(e)),
  })
  const progress = useQuery({ queryKey: ['dataset', staged?.id], queryFn: () => api.get<Dataset>(`/datasets/${staged!.id}`), enabled: step === 3 && !!staged, refetchInterval: (q) => (q.state.data?.status === 'processing' ? 1500 : false) })
  useEffect(() => { if (progress.data?.status === 'ready') qc.invalidateQueries({ queryKey: ['overview'] }) }, [progress.data?.status, qc])

  const p: Profile | undefined = staged?.profile
  const cols = p?.columns.map((c) => c.name) ?? []
  const steps = ['Upload', 'Validate & map', 'Ingest']
  return (
    <Card>
      <ol className="mb-6 flex items-center gap-3 text-xs">
        {steps.map((s, i) => (
          <li key={s} className="flex items-center gap-2">
            <span className={clsx('flex h-6 w-6 items-center justify-center rounded-full font-semibold', step > i + 1 ? 'bg-success text-on-primary' : step === i + 1 ? 'bg-primary text-on-primary' : 'bg-surface-2 text-fg-2')}>{step > i + 1 ? '✓' : i + 1}</span>
            <span className={step === i + 1 ? 'font-medium' : 'text-fg-2'}>{s}</span>{i < 2 && <span className="mx-1 h-px w-8 bg-line" />}
          </li>
        ))}
      </ol>

      {step === 1 && (
        <div className="space-y-4">
          <Field label="Dataset category" htmlFor="up-cat"><Select id="up-cat" value={category} onChange={(e) => setCategory(e.target.value as any)} className="max-w-xs">{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</Select></Field>
          <div role="button" tabIndex={0} aria-label="Choose a file to upload" onClick={() => inputRef.current?.click()} onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && inputRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) upload(f) }}
            className={clsx('flex cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed px-6 py-14 text-center transition-colors', drag ? 'border-primary bg-primary/5' : 'border-line hover:border-primary/60')}>
            <UploadCloud className="h-9 w-9 text-primary-2" />
            <p className="text-sm font-medium">Drag & drop a file, or click to browse</p>
            <p className="text-xs text-fg-2">CSV · JSON / NDJSON · Excel · Parquet · GeoJSON · NetCDF — up to the configured upload limit</p>
            <input ref={inputRef} type="file" accept={ACCEPT} className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = '' }} />
          </div>
          {uploadPct > 0 && <div><p className="mb-1 text-xs text-fg-2">Uploading {file?.name}… {uploadPct.toFixed(0)}%</p><ProgressBar value={uploadPct} /></div>}
          {uploadError && <p role="alert" className="rounded-lg bg-critical/10 p-3 text-sm text-critical">{uploadError}</p>}
        </div>
      )}

      {step === 2 && staged && p && (
        <form onSubmit={form.handleSubmit((v) => commit.mutate(v))} className="space-y-6">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            {[['File', staged.original_filename], ['Format', staged.file_format.toUpperCase()], ['Rows', fmtNum(p.row_count)], ['Columns', p.column_count], ['Quality score', `${p.quality_score.toFixed(1)} / 100`]].map(([k, v]) => (
              <div key={k as string} className="rounded-lg bg-surface-2 p-3"><p className="text-[11px] text-fg-2">{k}</p><p className="mt-0.5 truncate text-sm font-medium">{v}</p></div>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-5">
            {[['Missing cells', `${(p.missing_ratio * 100).toFixed(2)} %`], ['Duplicate rows', fmtNum(p.issues.duplicate_rows)], ['Duplicate keys', fmtNum(p.issues.duplicate_keys)], ['Invalid coordinates', fmtNum(p.issues.invalid_coordinates)], ['Invalid timestamps', fmtNum(p.issues.invalid_timestamps)]].map(([k, v]) => (
              <div key={k} className="flex justify-between rounded-lg border border-line px-3 py-2"><span className="text-fg-2">{k}</span><span className="font-medium">{v}</span></div>
            ))}
          </div>
          {Object.keys(p.issues.outliers).length > 0 && <p className="text-xs text-warning">Physically implausible values: {Object.entries(p.issues.outliers).map(([k, v]) => `${k}: ${v}`).join(', ')}</p>}
          <div>
            <p className="mb-2 text-sm font-medium">Column mapping</p>
            <p className="mb-3 text-xs text-fg-2">Map source columns to EarthScape fields. Suggestions were detected from column names; a timestamp (date or year) and at least one measurement are required for observations.</p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {ROLES.map((r) => (
                <Field key={r} label={r} htmlFor={`map-${r}`}>
                  <Select id={`map-${r}`} value={mapping[r] ?? ''} onChange={(e) => setMapping((m) => { const n = { ...m }; if (e.target.value) n[r] = e.target.value; else delete n[r]; return n })}>
                    <option value="">— not mapped —</option>{cols.map((c) => <option key={c}>{c}</option>)}
                  </Select>
                </Field>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-2 text-sm font-medium">Preview (first rows)</p>
            <PreviewTable rows={p.preview ?? []} />
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Dataset name" htmlFor="c-name" required error={form.formState.errors.name?.message}><Input id="c-name" {...form.register('name')} /></Field>
            <Field label="Source / provider" htmlFor="c-src" hint="e.g. NOAA NCEI GHCN-Daily"><Input id="c-src" {...form.register('source')} /></Field>
            <Field label="Category" htmlFor="c-cat"><Select id="c-cat" {...form.register('category')}>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</Select></Field>
            <Field label="Temperature unit in file" htmlFor="c-unit" hint="Converted to °C on ingest"><Select id="c-unit" {...form.register('temperature_unit')}><option value="C">Celsius</option><option value="F">Fahrenheit</option><option value="K">Kelvin</option></Select></Field>
            <div className="md:col-span-2"><Field label="Description" htmlFor="c-desc"><Textarea id="c-desc" {...form.register('description')} /></Field></div>
          </div>
          <div className="flex flex-wrap gap-x-6 gap-y-3">
            <Toggle checked={opts.drop_duplicates} onChange={(v) => setOpts({ ...opts, drop_duplicates: v })} label="Remove duplicate rows" />
            <Toggle checked={opts.drop_invalid_timestamps} onChange={(v) => setOpts({ ...opts, drop_invalid_timestamps: v })} label="Drop invalid timestamps" />
            <Toggle checked={opts.drop_invalid_coordinates} onChange={(v) => setOpts({ ...opts, drop_invalid_coordinates: v })} label="Drop invalid coordinates" />
            <Toggle checked={opts.flag_outliers} onChange={(v) => setOpts({ ...opts, flag_outliers: v })} label="Null-out implausible values" />
            <Toggle checked={opts.load_observations} onChange={(v) => setOpts({ ...opts, load_observations: v })} label="Load observations into MongoDB" />
            <Toggle checked={opts.is_simulated} onChange={(v) => setOpts({ ...opts, is_simulated: v })} label="This dataset is simulated / synthetic" />
          </div>
          <div className="flex justify-between">
            <Button type="button" variant="ghost" icon={<ArrowLeft className="h-4 w-4" />} onClick={() => { setStep(1); setStaged(null) }}>Choose another file</Button>
            <Button type="submit" loading={commit.isPending}>Confirm & ingest</Button>
          </div>
        </form>
      )}

      {step === 3 && (
        <div className="mx-auto max-w-lg space-y-4 py-6 text-center">
          {progress.data?.status === 'ready' ? <CheckCircle2 className="mx-auto h-10 w-10 text-success" /> : <UploadCloud className="mx-auto h-10 w-10 animate-pulse text-primary-2" />}
          <p className="text-sm font-medium">{progress.data?.status === 'ready' ? 'Dataset ready' : progress.data?.status === 'failed' ? 'Ingestion failed' : 'Ingesting…'}</p>
          <ProgressBar value={progress.data?.ingestion?.progress ?? 0} tone={progress.data?.status === 'failed' ? 'critical' : 'primary'} />
          <p className="text-xs text-fg-2">{progress.data?.ingestion?.error || progress.data?.ingestion?.message}</p>
          {progress.data?.status === 'ready' && <p className="text-xs text-fg-2">{fmtNum(progress.data.record_count)} records stored in {progress.data.storage?.normalized_parts.length} HDFS partitions; {fmtNum(progress.data.observations_loaded)} observations loaded.</p>}
          <div className="flex justify-center gap-2">
            <Button variant="secondary" onClick={() => { setStep(1); setStaged(null); setFile(null) }}>Upload another</Button>
            <Button onClick={onDone}>View datasets</Button>
          </div>
        </div>
      )}
    </Card>
  )
}

function StorageBrowser() {
  const [path, setPath] = useState('')
  const toast = useToast()
  const q = useQuery({ queryKey: ['browse', path], queryFn: () => api.get<any>('/storage/browse', { path }) })
  const parts = path.split('/').filter(Boolean)
  return (
    <Card title="HDFS browser" subtitle={q.data?.absolute} actions={<Button variant="ghost" size="sm" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={() => q.refetch()}>Refresh</Button>}>
      <nav className="mb-3 flex flex-wrap items-center gap-1 text-xs" aria-label="Path">
        <button className="text-primary-2 hover:underline" onClick={() => setPath('')}>/earthscape</button>
        {parts.map((p, i) => <span key={i} className="flex items-center gap-1"><span className="text-fg-2">/</span><button className="text-primary-2 hover:underline" onClick={() => setPath(parts.slice(0, i + 1).join('/'))}>{p}</button></span>)}
      </nav>
      <QueryState query={q} empty={(d) => d.items.length === 0 && <EmptyState title="Empty directory" />}>
        {(d) => (
          <Table>
            <thead><tr><th>Name</th><th className="text-right">Size</th><th>Replication</th><th>Owner</th><th>Modified</th><th /></tr></thead>
            <tbody>
              {d.items.map((it: any) => (
                <tr key={it.path}>
                  <td>{it.type === 'DIRECTORY'
                    ? <button className="flex items-center gap-2 text-left hover:text-primary-2" onClick={() => setPath(it.path)}><Folder className="h-4 w-4 text-warning" />{it.name}</button>
                    : <span className="flex items-center gap-2"><FileIcon className="h-4 w-4 text-fg-2" />{it.name}</span>}</td>
                  <td className="text-right text-fg-2">{it.type === 'FILE' ? fmtBytes(it.size) : ''}</td>
                  <td className="text-fg-2">{it.replication ?? ''}</td><td className="text-fg-2">{it.owner ?? ''}</td>
                  <td className="text-xs text-fg-2">{fmtDate(new Date(it.modified * 1000).toISOString(), true)}</td>
                  <td>{it.type === 'FILE' && <Button variant="ghost" size="sm" aria-label={`Download ${it.name}`} onClick={() => downloadFile('/storage/download', { path: it.path }, it.name).catch((e) => toast.error('Download failed', errorMessage(e)))}><Download className="h-3.5 w-3.5" /></Button>}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </QueryState>
    </Card>
  )
}
