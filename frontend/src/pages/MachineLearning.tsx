import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, Cell, Scatter, ScatterChart, XAxis, YAxis, ZAxis } from 'recharts'
import { BrainCircuit, CheckCircle2, Play } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtBytes, fmtDate, fmtNum, fmtRelative, MONTHS } from '../lib/format'
import type { MlModel } from '../lib/types'
import { useWsListener } from '../lib/ws'
import { axisProps, ChartBox, ChartTooltip, gridProps, StationSelect, useStations } from '../components/charts'
import { Badge, Button, Card, EmptyState, Field, Input, LoadingBlock, Modal, PageHeader, QueryState, Select, StatusBadge, Table, Tabs } from '../components/ui'
import { useToast } from '../components/ui/toast'
import { MlSchedulePanel } from '../components/compliance'

const TYPE_LABEL: Record<string, string> = { trend: 'Temperature trend forecast', anomaly: 'Anomaly detection', correlation: 'Correlation analysis', impact: 'Hot-month impact indicator' }
const ALGO_LABEL: Record<string, string> = { seasonal_linear_regression: 'Seasonal linear regression', ridge_autoregressive: 'Ridge autoregressive', random_forest: 'Random forest', gradient_boosting: 'Gradient boosting', logistic_regression: 'Logistic regression', decomposition_ensemble: 'Decomposition ensemble', trend_full: 'Climatology + trend (full record)', trend_full_ar: 'Climatology + trend (full) + AR(3)', trend_30y_ar: 'Climatology + trend (30 y) + AR(3)', trend_20y_ar: 'Climatology + trend (20 y) + AR(3)', level_60m: '30-y climatology + recent level', damped_trend: 'Damped trend', climatology_30y: '30-year climatology', seasonal_naive: 'Repeat last year', climatology: 'Long-term monthly average' }

function TrendCandidates({ m }: { m: any }) {
  const rows = Object.entries(m.candidates as Record<string, any>).sort((a, b) => a[1].rank - b[1].rank)
  const fmt = (v: number | null | undefined, d = 3) => (v == null ? '—' : v.toFixed(d))
  return (
    <div className="space-y-3">
      <Table><thead><tr><th>Candidate</th><th className="text-right">Backtest RMSE</th><th className="text-right">MAE</th><th className="text-right">Bias</th></tr></thead>
        <tbody>
          <tr className="font-medium"><td className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-success" />Ensemble (selected)</td><td className="text-right">{fmt(m.metrics.rmse)}</td><td className="text-right">{fmt(m.metrics.mae)}</td><td className="text-right">{fmt(m.metrics.bias, 2)}</td></tr>
          {rows.map(([k, v]) => (
            <tr key={k}><td className="flex items-center gap-1.5 text-fg-2">{v.in_ensemble ? <span className="h-1.5 w-1.5 rounded-full bg-primary" title="Ensemble member" /> : <span className="h-1.5 w-1.5" />}{ALGO_LABEL[k] ?? k}</td><td className="text-right">{fmt(v.backtest.rmse)}</td><td className="text-right">{fmt(v.backtest.mae)}</td><td className="text-right">{fmt(v.backtest.bias, 2)}</td></tr>
          ))}
          {Object.entries((m.baseline ?? {}) as Record<string, any>).map(([k, v]) => (
            <tr key={k}><td className="pl-5 italic text-fg-2">Baseline: {ALGO_LABEL[k] ?? k}</td><td className="text-right text-fg-2">{fmt(v.rmse)}</td><td className="text-right text-fg-2">{fmt(v.mae)}</td><td className="text-right text-fg-2">{fmt(v.bias, 2)}</td></tr>
          ))}
        </tbody></Table>
      {m.error_by_lead && (
        <div><p className="mb-1 text-xs font-medium text-fg-2">Backtest error by months ahead (RMSE, °C)</p>
          <ChartBox height={140}><BarChart data={m.error_by_lead} margin={{ left: -20, right: 4 }}><XAxis dataKey="lead" {...axisProps} fontSize={10} /><YAxis {...axisProps} fontSize={10} /><ChartTooltip formatter={(v: any) => [`${Number(v).toFixed(2)} °C`, 'RMSE']} labelFormatter={(l) => `${l} months ahead`} /><Bar dataKey="rmse" fill="var(--es-info)" radius={[3, 3, 0, 0]} /></BarChart></ChartBox></div>
      )}
    </div>
  )
}

export default function MachineLearning() {
  const [tab, setTab] = useState<'models' | 'train' | 'correlation' | 'impact' | 'schedule'>('models')
  const qc = useQueryClient()
  useWsListener((m) => { if (m.channel === 'jobs' && m.type === 'ml_task') { qc.invalidateQueries({ queryKey: ['ml-tasks'] }); qc.invalidateQueries({ queryKey: ['ml-models'] }); qc.invalidateQueries({ queryKey: ['ml-latest'] }) } }, [])
  return (
    <>
      <PageHeader title="Machine Learning" description="scikit-learn models trained on the ingested observations and MapReduce outputs. Every model is versioned with its evaluation metrics, validation method and limitations." />
      <Tabs tabs={[{ id: 'models', label: 'Model registry' }, { id: 'train', label: 'Training' }, { id: 'correlation', label: 'Correlation' }, { id: 'impact', label: 'Impact indicator' }, { id: 'schedule', label: 'Auto-refresh' }]} value={tab} onChange={setTab} />
      {tab === 'models' && <Registry />}
      {tab === 'schedule' && <MlSchedulePanel />}
      {tab === 'train' && <Training />}
      {tab === 'correlation' && <Correlation />}
      {tab === 'impact' && <Impact />}
    </>
  )
}

function Registry() {
  const [type, setType] = useState('')
  const [status, setStatus] = useState('active')
  const [open, setOpen] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['ml-models', type, status], queryFn: () => api.get<MlModel[]>('/ml/models', { model_type: type, status }) })
  return (
    <Card actions={<>
      <Select aria-label="Model type" value={type} onChange={(e) => setType(e.target.value)} className="h-8 w-auto text-xs"><option value="">All types</option>{Object.entries(TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
      <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className="h-8 w-auto text-xs"><option value="active">Active</option><option value="archived">Archived</option><option value="candidate">Candidates</option><option value="rejected">Rejected challengers</option><option value="">All versions</option></Select>
    </>} title="Model registry">
      <QueryState query={q} empty={(d) => d.length === 0 && <EmptyState icon={<BrainCircuit className="h-5 w-5" />} title="No models yet" description="Train a model from the Training tab." />}>
        {(d) => (
          <Table>
            <thead><tr><th>Model</th><th>Type</th><th>Algorithm</th><th>Version</th><th>Key metrics</th><th>Status</th><th>Trained</th></tr></thead>
            <tbody>{d.map((m) => (
              <tr key={m.id} className="cursor-pointer" onClick={() => setOpen(m.id)}>
                <td className="max-w-[280px]"><p className="truncate font-medium">{m.name}</p><p className="font-mono text-[10px] text-fg-2">{m.scope}</p></td>
                <td className="text-xs">{TYPE_LABEL[m.model_type]}</td>
                <td className="text-xs">{ALGO_LABEL[m.algorithm] ?? m.algorithm}</td>
                <td>v{m.version}</td>
                <td className="text-xs"><MetricSummary m={m} /></td>
                <td><StatusBadge status={m.status} /></td>
                <td className="text-xs text-fg-2">{fmtRelative(m.created_at)}</td>
              </tr>
            ))}</tbody>
          </Table>
        )}
      </QueryState>
      {open && <ModelDetail id={open} onClose={() => setOpen(null)} />}
    </Card>
  )
}

function MetricSummary({ m }: { m: MlModel }) {
  const x = m.metrics || {}
  if (m.model_type === 'trend') return <span>RMSE {x.rmse?.toFixed(2)} °C · MAE {x.mae?.toFixed(2)} · R² {x.r2?.toFixed(2)}</span>
  if (m.model_type === 'impact') return <span>F1 {x.f1?.toFixed(2)} · AUC {x.roc_auc?.toFixed(2)} · P {x.precision?.toFixed(2)} · R {x.recall?.toFixed(2)}</span>
  if (m.model_type === 'anomaly') return <span>{fmtNum(x.anomalies)} anomalies</span>
  if (m.model_type === 'correlation') return <span>{fmtNum(x.n_months)} station-months</span>
  return null
}

function ModelDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['ml-model', id], queryFn: () => api.get<MlModel>(`/ml/models/${id}`) })
  const activate = useMutation({ mutationFn: () => api.post(`/ml/models/${id}/activate`), onSuccess: () => { toast.success('Model activated'); qc.invalidateQueries({ queryKey: ['ml-models'] }); qc.invalidateQueries({ queryKey: ['ml-model', id] }) }, onError: (e) => toast.error('Activation failed', errorMessage(e)) })
  const m = q.data
  return (
    <Modal open onClose={onClose} title={m ? `${m.name} · v${m.version}` : 'Model'} wide footer={m && can('ml:manage') && m.status !== 'active' ? <Button loading={activate.isPending} onClick={() => activate.mutate()}>Make this version active</Button> : undefined}>
      {!m ? <LoadingBlock /> : (
        <div className="space-y-5 text-sm">
          <div className="flex flex-wrap gap-2"><StatusBadge status={m.status} /><Badge tone="primary">{ALGO_LABEL[m.algorithm] ?? m.algorithm}</Badge><span className="text-xs text-fg-2">Trained {fmtDate(m.created_at, true)}</span></div>
          {m.target && <p><span className="text-fg-2">Target:</span> {m.target}</p>}
          {m.features && <p className="text-xs"><span className="text-fg-2">Features:</span> <span className="font-mono">{m.features.join(', ')}</span></p>}
          {m.validation && <p className="text-xs"><span className="text-fg-2">Validation:</span> {m.validation.method}{m.validation.folds ? ` · ${m.validation.folds} forecast origins × ${m.validation.test_months} months` : ''}{m.validation.split_date &&` · test from ${m.validation.split_date} (${m.validation.test_months} months)`}{m.validation.n_test && ` · ${fmtNum(m.validation.n_train)} train / ${fmtNum(m.validation.n_test)} test`}</p>}
          {m.selection && <p className="text-xs"><span className="text-fg-2">Selection:</span> {m.selection}</p>}
          {m.candidates && (
            <div>
              <p className="mb-2 text-xs font-medium text-fg-2">Candidate comparison</p>
              {m.model_type === 'trend' && m.algorithm === 'decomposition_ensemble' ? (
                <TrendCandidates m={m} />
              ) : m.model_type === 'trend' ? (
                <Table><thead><tr><th>Algorithm</th><th className="text-right">Recursive RMSE</th><th className="text-right">Recursive MAE</th><th className="text-right">Recursive R²</th><th className="text-right">1-step RMSE</th></tr></thead>
                  <tbody>{Object.entries(m.candidates).map(([k, v]: [string, any]) => (
                    <tr key={k}><td className="flex items-center gap-1.5">{k === m.algorithm && <CheckCircle2 className="h-3.5 w-3.5 text-success" />}{ALGO_LABEL[k] ?? k}</td><td className="text-right">{v.recursive.rmse.toFixed(3)}</td><td className="text-right">{v.recursive.mae.toFixed(3)}</td><td className="text-right">{v.recursive.r2.toFixed(3)}</td><td className="text-right text-fg-2">{v.one_step.rmse.toFixed(3)}</td></tr>
                  ))}
                    {m.baseline?.seasonal_naive && <tr><td className="text-fg-2">Seasonal naive baseline (same month last year)</td><td className="text-right text-fg-2">{m.baseline.seasonal_naive.rmse.toFixed(3)}</td><td className="text-right text-fg-2">{m.baseline.seasonal_naive.mae.toFixed(3)}</td><td className="text-right text-fg-2">{m.baseline.seasonal_naive.r2.toFixed(3)}</td><td /></tr>}
                  </tbody></Table>
              ) : (
                <Table><thead><tr><th>Algorithm</th><th className="text-right">Precision</th><th className="text-right">Recall</th><th className="text-right">F1</th><th className="text-right">ROC AUC</th><th className="text-right">Brier</th></tr></thead>
                  <tbody>{Object.entries(m.candidates).map(([k, v]: [string, any]) => (
                    <tr key={k}><td className="flex items-center gap-1.5">{k === m.algorithm && <CheckCircle2 className="h-3.5 w-3.5 text-success" />}{ALGO_LABEL[k] ?? k}</td><td className="text-right">{v.precision}</td><td className="text-right">{v.recall}</td><td className="text-right">{v.f1}</td><td className="text-right">{v.roc_auc}</td><td className="text-right">{v.brier ?? '—'}</td></tr>
                  ))}</tbody></Table>
              )}
            </div>
          )}
          {m.feature_importance && (
            <div><p className="mb-2 text-xs font-medium text-fg-2">Feature importance / coefficients</p>
              <ChartBox height={170}><BarChart data={Object.entries(m.feature_importance).map(([k, v]) => ({ k, v }))} layout="vertical" margin={{ left: 20 }}><XAxis type="number" {...axisProps} /><YAxis type="category" dataKey="k" {...axisProps} width={60} /><ChartTooltip /><Bar dataKey="v" fill="var(--es-s1)" radius={[0, 4, 4, 0]} /></BarChart></ChartBox></div>
          )}
          {m.interval && <p className="text-xs text-fg-2">Prediction interval: {m.interval.method}{m.interval.sigma_c != null && ` (σ = ${m.interval.sigma_c.toFixed(3)} °C)`}{m.interval.coverage_95_backtest != null && ` · the 95% interval contained ${(m.interval.coverage_95_backtest * 100).toFixed(1)}% of backtest outcomes`}</p>}
          {m.model_type === 'impact' && m.reference_brier != null && <p className="text-xs text-fg-2">Brier score of an uninformed forecast (always the training base rate): {m.reference_brier}. Lower is better; the selected model scores {m.metrics.brier}. Decision threshold {m.threshold}.</p>}
          {m.model_type === 'anomaly' && <AnomalyModelInfo m={m} />}
          {m.evaluation_note && <p className="rounded-lg bg-info/10 p-3 text-xs text-info">{m.evaluation_note}</p>}
          {m.limitations && <p className="rounded-lg bg-warning/10 p-3 text-xs text-warning">{m.limitations}</p>}
          {m.artifact_path && <p className="text-xs text-fg-2">Artifact <span className="font-mono">{m.artifact_path}</span> ({fmtBytes(m.artifact_bytes)}) in HDFS</p>}
        </div>
      )}
    </Modal>
  )
}

function AnomalyModelInfo({ m }: { m: MlModel }) {
  const x = m.metrics
  return (
    <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
      <div className="rounded-lg bg-surface-2 p-3"><p className="text-fg-2">By method</p>{Object.entries(x.by_method ?? {}).map(([k, v]) => <p key={k} className="flex justify-between"><span>{k}</span><b>{fmtNum(v as number)}</b></p>)}</div>
      <div className="rounded-lg bg-surface-2 p-3"><p className="text-fg-2">By severity</p>{Object.entries(x.by_severity ?? {}).map(([k, v]) => <p key={k} className="flex justify-between capitalize"><span>{k}</span><b>{fmtNum(v as number)}</b></p>)}</div>
      <div className="rounded-lg bg-surface-2 p-3"><p className="text-fg-2">Method agreement</p><p>{typeof x.method_agreement === 'number' ? `${(x.method_agreement * 100).toFixed(1)}% of z-score flags also flagged by Isolation Forest` : JSON.stringify(x.method_agreement)}</p></div>
    </div>
  )
}

function Training() {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const tasks = useQuery({ queryKey: ['ml-tasks'], queryFn: () => api.get<any[]>('/ml/tasks'), refetchInterval: 5000 })
  const [station, setStation] = useState('')
  const [horizon, setHorizon] = useState(24)
  const [testMonths, setTestMonths] = useState(24)
  const [z, setZ] = useState(3)
  const [contam, setContam] = useState(0.005)
  const launched = (label: string) => ({ onSuccess: () => { toast.success(`${label} started`, 'Training runs in the background; results appear in the registry.'); qc.invalidateQueries({ queryKey: ['ml-tasks'] }) }, onError: (e: unknown) => toast.error(`${label} failed to start`, errorMessage(e)) })
  const trend = useMutation({ mutationFn: () => api.post('/ml/train/trend', { station_id: station, horizon_months: horizon, test_months: testMonths }), ...launched('Trend training') })
  const anomalies = useMutation({ mutationFn: () => api.post('/ml/anomalies/run', { z_threshold: z, contamination: contam }), ...launched('Anomaly detection') })
  const corr = useMutation({ mutationFn: () => api.post('/ml/correlation/run', {}), ...launched('Correlation analysis') })
  const impact = useMutation({ mutationFn: () => api.post('/ml/train/impact'), ...launched('Impact model training') })
  if (!can('ml:manage')) return <Card><EmptyState title="Training requires administrator access" description="Analysts can view models, metrics and predictions." /></Card>
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
      <div className="space-y-6 xl:col-span-2">
        <Card title="Temperature trend forecast" subtitle="Compares 4 regressors on a recursive multi-step hold-out and keeps the best">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Field label="Station" htmlFor="t-st"><StationSelect id="t-st" value={station} onChange={setStation} allowAll={false} className="w-full" /></Field>
            <Field label="Forecast horizon (months)" htmlFor="t-h"><Input id="t-h" type="number" min={1} max={120} value={horizon} onChange={(e) => setHorizon(+e.target.value)} /></Field>
            <Field label="Backtest window (months)" hint="Each of up to 6 starting points forecasts this many months" htmlFor="t-t"><Input id="t-t" type="number" min={12} max={60} value={testMonths} onChange={(e) => setTestMonths(+e.target.value)} /></Field>
          </div>
          <Button className="mt-4" icon={<Play className="h-4 w-4" />} disabled={!station} loading={trend.isPending} onClick={() => trend.mutate()}>Train model</Button>
        </Card>
        <Card title="Anomaly detection" subtitle="Day-of-year z-scores, rainfall percentiles and Isolation Forest across all stations">
          <div className="grid grid-cols-2 gap-3">
            <Field label="|z| threshold" htmlFor="a-z"><Input id="a-z" type="number" min={2} max={6} step={0.5} value={z} onChange={(e) => setZ(+e.target.value)} /></Field>
            <Field label="Isolation Forest contamination" htmlFor="a-c"><Input id="a-c" type="number" min={0.001} max={0.1} step={0.001} value={contam} onChange={(e) => setContam(+e.target.value)} /></Field>
          </div>
          <Button className="mt-4" icon={<Play className="h-4 w-4" />} loading={anomalies.isPending} onClick={() => anomalies.mutate()}>Run detection</Button>
        </Card>
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <Card title="Correlation analysis" subtitle="Pearson & Spearman on deseasonalised anomalies, plus temperature vs world CO2">
            <Button icon={<Play className="h-4 w-4" />} loading={corr.isPending} onClick={() => corr.mutate()}>Run analysis</Button>
          </Card>
          <Card title="Hot-month impact indicator" subtitle="Classifier for months with frequent extreme heat">
            <Button icon={<Play className="h-4 w-4" />} loading={impact.isPending} onClick={() => impact.mutate()}>Train model</Button>
          </Card>
        </div>
      </div>
      <Card title="Training tasks" subtitle="This backend session">
        {tasks.isLoading ? <LoadingBlock /> : tasks.data?.length === 0 ? <EmptyState title="No tasks yet" /> : (
          <ul className="space-y-2">{tasks.data?.map((t) => (
            <li key={t.id} className="rounded-lg bg-surface-2 p-3 text-xs">
              <div className="flex items-center justify-between"><span className="font-medium capitalize">{t.kind}</span><StatusBadge status={t.status} /></div>
              <p className="mt-1 text-fg-2">{fmtRelative(t.started_at)} · {t.by}</p>
              {t.error && <p className="mt-1 text-critical">{t.error}</p>}
            </li>
          ))}</ul>
        )}
      </Card>
    </div>
  )
}

function Correlation() {
  const q = useQuery({ queryKey: ['ml-latest', 'correlation'], queryFn: () => api.get<MlModel | null>('/ml/latest/correlation') })
  const [method, setMethod] = useState<'pearson' | 'spearman'>('pearson')
  const stations = useStations()
  return (
    <QueryState query={q} empty={(d) => !d && <Card><EmptyState title="No correlation analysis yet" description="Run it from the Training tab." /></Card>}>
      {(m) => {
        const r = m!.result
        const vars: string[] = r.variables
        const mat: number[][] = r[method].matrix
        const pv: number[][] = r[method].p_values
        const col = (v: number) => (v >= 0 ? `rgba(239,100,97,${Math.abs(v)})` : `rgba(85,166,217,${Math.abs(v)})`)
        const name = (id: string) => stations.data?.find((s) => s.station_id === id)?.station_name ?? id
        return (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Card title="Correlation matrix" subtitle={`Deseasonalised monthly anomalies · n = ${fmtNum(r.n_months)} station-months`} actions={<Select aria-label="Method" value={method} onChange={(e) => setMethod(e.target.value as any)} className="h-8 w-auto text-xs"><option value="pearson">Pearson r</option><option value="spearman">Spearman ρ</option></Select>}>
              <div className="overflow-x-auto">
                <table className="text-xs"><thead><tr><th />{vars.map((v) => <th key={v} className="px-2 py-1 font-mono font-normal text-fg-2">{v}</th>)}</tr></thead>
                  <tbody>{vars.map((a, i) => (
                    <tr key={a}><th className="pr-2 text-right font-mono font-normal text-fg-2">{a}</th>
                      {vars.map((b, j) => <td key={b} title={`p = ${pv[i][j].toExponential(2)}`} className="h-12 w-16 rounded text-center font-medium" style={{ background: col(mat[i][j]) }}>{mat[i][j].toFixed(2)}{i !== j && pv[i][j] < 0.05 && '*'}</td>)}</tr>
                  ))}</tbody></table>
              </div>
              <p className="mt-3 text-[11px] text-fg-2">* p &lt; 0.05. Monthly climatology removed per station before correlating. {m!.note}</p>
            </Card>
            <Card title="Temperature vs precipitation by station" subtitle="Pearson r of monthly anomalies">
              <ChartBox height={300}>
                <BarChart data={(r.per_station_temp_precip ?? []).map((s: any) => ({ ...s, name: name(s.station_id) }))} layout="vertical" margin={{ left: 40, right: 16 }}>
                  <CartesianGrid {...gridProps} horizontal={false} vertical /><XAxis type="number" domain={[-1, 1]} {...axisProps} /><YAxis type="category" dataKey="name" {...axisProps} width={90} fontSize={10} />
                  <ChartTooltip formatter={(v: any, n) => [Number(v).toFixed(3), n]} />
                  <Bar dataKey="pearson_r">{(r.per_station_temp_precip ?? []).map((s: any, i: number) => <Cell key={i} fill={s.pearson_r >= 0 ? 'var(--es-critical)' : 'var(--es-info)'} fillOpacity={s.pearson_p < 0.05 ? 1 : 0.4} />)}</Bar>
                </BarChart>
              </ChartBox>
              <p className="text-[11px] text-fg-2">Faded bars are not significant (p ≥ 0.05).</p>
            </Card>
            <Card className="xl:col-span-2" title="Annual temperature anomaly vs world CO2 emissions" subtitle={r.temperature_vs_co2 ? `${r.temperature_vs_co2.n_years} years · Pearson r ${r.temperature_vs_co2.pearson_r} · Spearman ρ ${r.temperature_vs_co2.spearman_rho}` : undefined}>
              {r.temperature_vs_co2 ? (<>
                <ChartBox height={300}>
                  <ScatterChart margin={{ left: 0, right: 16 }}>
                    <CartesianGrid {...gridProps} /><XAxis type="number" dataKey="x" name="World CO2" unit=" Mt" {...axisProps} tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`} /><YAxis type="number" dataKey="y" name="Anomaly" unit=" °C" {...axisProps} /><ZAxis dataKey="year" name="Year" />
                    <ChartTooltip /><Scatter data={r.temperature_vs_co2.points} fill="var(--es-s1)" />
                  </ScatterChart>
                </ChartBox>
                <p className="mt-2 rounded-lg bg-warning/10 p-3 text-xs text-warning">{r.temperature_vs_co2.caution}</p>
              </>) : <p className="text-sm text-fg-2">{r.temperature_vs_co2_unavailable}</p>}
              <p className="mt-2 text-[11px] text-fg-2">Sources: {m!.sources?.join(' · ')}</p>
            </Card>
          </div>
        )
      }}
    </QueryState>
  )
}

function Impact() {
  const q = useQuery({ queryKey: ['ml-latest', 'impact'], queryFn: () => api.get<MlModel | null>('/ml/latest/impact') })
  const stations = useStations()
  return (
    <QueryState query={q} empty={(d) => !d && <Card><EmptyState title="No impact model yet" description="Train it from the Training tab." /></Card>}>
      {(m) => {
        const x = m!.metrics
        const name = (id: string) => stations.data?.find((s) => s.station_id === id)?.station_name ?? id
        const outlook = m!.outlook.map((o: any) => ({ ...o, name: name(o.station_id) })).sort((a: any, b: any) => b.probability_hot_month - a.probability_hot_month)
        return (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <Card title={m!.name} subtitle={`${ALGO_LABEL[m!.algorithm] ?? m!.algorithm} · v${m!.version}`}>
              <p className="text-xs text-fg-2">{m!.target}</p>
              <div className="mt-4 grid grid-cols-2 gap-3">
                {[['Precision', x.precision], ['Recall', x.recall], ['F1 score', x.f1], ['ROC AUC', x.roc_auc]].map(([k, v]) => <div key={k as string} className="rounded-lg bg-surface-2 p-3"><p className="text-[11px] text-fg-2">{k}</p><p className="text-xl font-semibold">{(v as number).toFixed(3)}</p></div>)}
              </div>
              <p className="mt-3 text-xs text-fg-2">Base rate of hot months: train {(m!.base_rate.train * 100).toFixed(1)}% · test {(m!.base_rate.test * 100).toFixed(1)}%. Validation: {m!.validation.method}.</p>
              <p className="mt-3 rounded-lg bg-warning/10 p-3 text-xs text-warning">{m!.limitations}</p>
            </Card>
            <Card className="xl:col-span-2" title="Next-month outlook" subtitle="Probability that the month after each station's latest complete month is a hot month">
              <ChartBox height={320}>
                <BarChart data={outlook} margin={{ left: -10, bottom: 40 }}>
                  <CartesianGrid {...gridProps} /><XAxis dataKey="name" {...axisProps} angle={-25} textAnchor="end" interval={0} height={60} fontSize={10} /><YAxis {...axisProps} domain={[0, 1]} tickFormatter={(v) => `${v * 100}%`} />
                  <ChartTooltip formatter={(v: any) => [`${(Number(v) * 100).toFixed(1)}%`, 'Probability']} labelFormatter={(l) => { const o = outlook.find((x: any) => x.name === l); return o ? `${l} · ${MONTHS[o.month - 1]} ${o.year}` : l }} />
                  <Bar dataKey="probability_hot_month" radius={[4, 4, 0, 0]}>{outlook.map((o: any, i: number) => <Cell key={i} fill={o.probability_hot_month >= 0.5 ? 'var(--es-critical)' : o.probability_hot_month >= 0.25 ? 'var(--es-warning)' : 'var(--es-primary)'} />)}</Bar>
                </BarChart>
              </ChartBox>
            </Card>
          </div>
        )
      }}
    </QueryState>
  )
}
