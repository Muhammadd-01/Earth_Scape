import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, XAxis, YAxis } from 'recharts'
import { Play } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtNum } from '../lib/format'
import type { MlModel } from '../lib/types'
import { axisProps, ChartBox, ChartTooltip, gridProps } from '../components/charts'
import { Badge, Button, Card, EmptyState, Field, Input, LoadingBlock, PageHeader, Select, Table } from '../components/ui'
import { useToast } from '../components/ui/toast'

export default function Predictions() {
  const { can } = useAuth()
  const toast = useToast()
  const qc = useQueryClient()
  const models = useQuery({ queryKey: ['ml-models', 'trend', 'active'], queryFn: () => api.get<MlModel[]>('/ml/models', { model_type: 'trend', status: 'active' }) })
  const [modelId, setModelId] = useState('')
  const model = models.data?.find((m) => m.id === modelId) ?? models.data?.[0]
  const preds = useQuery({ queryKey: ['predictions', model?.scope], enabled: !!model, queryFn: () => api.get<any[]>('/ml/predictions', { scope: model!.scope, limit: 10 }) })
  const latestId = preds.data?.find((p) => p.model_id === model?.id)?.id ?? preds.data?.[0]?.id
  const [predId, setPredId] = useState('')
  const pid = predId && preds.data?.some((p) => p.id === predId) ? predId : latestId
  const pred = useQuery({ queryKey: ['prediction', pid], enabled: !!pid, queryFn: () => api.get<any>(`/ml/predictions/${pid}`) })
  const [horizon, setHorizon] = useState(24)
  const run = useMutation({
    mutationFn: () => api.post<any>('/ml/predict', { model_id: model!.id, horizon_months: horizon }),
    onSuccess: (p) => { toast.success('Forecast generated', `${p.horizon} months stored in HDFS`); setPredId(p.id); qc.invalidateQueries({ queryKey: ['predictions'] }) },
    onError: (e) => toast.error('Prediction failed', errorMessage(e)),
  })

  const data = useMemo(() => {
    if (!pred.data) return []
    const h = pred.data.history.slice(-120).map((r: any) => ({ date: r.date.slice(0, 7), observed: r.observed_c }))
    const f = pred.data.forecast.map((r: any) => ({ date: r.date.slice(0, 7), predicted: r.predicted_c, band: [r.lower_c, r.upper_c] }))
    if (h.length && f.length) f.unshift({ date: h[h.length - 1].date, predicted: h[h.length - 1].observed, band: [h[h.length - 1].observed, h[h.length - 1].observed] })
    return [...h, ...f]
  }, [pred.data])

  return (
    <>
      <PageHeader title="Predictions" description="Monthly mean temperature forecasts from the active trend model of each station, with 95% intervals calibrated on rolling-origin backtests." />
      {models.isLoading ? <LoadingBlock /> : !models.data?.length ? <Card><EmptyState title="No trained trend models" description="Train a temperature trend model in Machine Learning first." /></Card> : (
        <>
          <div className="card mb-5 flex flex-wrap items-end gap-3 p-4">
            <Field label="Station model" htmlFor="p-m"><Select id="p-m" value={model?.id} onChange={(e) => { setModelId(e.target.value); setPredId('') }} className="min-w-[280px]">{models.data.map((m) => <option key={m.id} value={m.id}>{m.name.replace('Temperature trend forecast — ', '')} · v{m.version}</option>)}</Select></Field>
            {preds.data && preds.data.length > 1 && <Field label="Forecast run" htmlFor="p-r"><Select id="p-r" value={pid} onChange={(e) => setPredId(e.target.value)}>{preds.data.map((p) => <option key={p.id} value={p.id}>{fmtDate(p.created_at, true)} · {p.horizon} mo · model v{p.model_version}</option>)}</Select></Field>}
            {can('predictions:run') && <>
              <Field label="Horizon (months)" htmlFor="p-h"><Input id="p-h" type="number" min={1} max={120} value={horizon} onChange={(e) => setHorizon(+e.target.value)} className="w-28" /></Field>
              <Button icon={<Play className="h-4 w-4" />} loading={run.isPending} onClick={() => run.mutate()}>Generate forecast</Button>
            </>}
          </div>
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2" title="Observed and forecast monthly mean temperature" subtitle={model ? `${model.algorithm === 'decomposition_ensemble' ? 'Ensemble of 3 best backtested models' : model.algorithm.replace(/_/g, ' ')} · last observed month ${model.last_observed?.slice(0, 7)}` : undefined}>
              {pred.isLoading ? <LoadingBlock rows={8} /> : !pred.data ? <EmptyState title="No forecast yet" /> : (<>
                <ChartBox height={360}>
                  <ComposedChart data={data} margin={{ left: -10, right: 8 }}>
                    <CartesianGrid {...gridProps} /><XAxis dataKey="date" {...axisProps} minTickGap={40} /><YAxis {...axisProps} unit="°" />
                    <ChartTooltip formatter={(v: any, n) => [Array.isArray(v) ? `${v[0]?.toFixed(1)} – ${v[1]?.toFixed(1)} °C` : v == null ? '—' : `${Number(v).toFixed(2)} °C`, n]} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Area dataKey="band" name="95% interval" stroke="none" fill="var(--es-s1)" fillOpacity={0.18} />
                    <Line dataKey="observed" name="Observed" stroke="var(--es-info)" dot={false} strokeWidth={1.6} connectNulls={false} />
                    <Line dataKey="predicted" name="Forecast" stroke="var(--es-s1)" strokeDasharray="5 3" dot={false} strokeWidth={2} />
                    {pred.data.forecast[0] && <ReferenceLine x={pred.data.forecast[0].date.slice(0, 7)} stroke="var(--es-text-2)" strokeDasharray="2 2" label={{ value: 'forecast →', fill: 'var(--es-text-2)', fontSize: 10, position: 'insideTopLeft' }} />}
                  </ComposedChart>
                </ChartBox>
                <p className="mt-2 text-[11px] text-fg-2">Stored at <span className="font-mono">{pred.data.storage_path}</span>. Intervals are calibrated on backtest errors, vary by season and widen beyond two years; treat long horizons as indicative only.</p>
              </>)}
            </Card>
            <Card title="Model accuracy" subtitle={model?.validation?.folds ? 'Rolling-origin backtest' : 'Recursive multi-step hold-out'}>
              {model && (
                <div className="space-y-4 text-sm">
                  <div className="grid grid-cols-3 gap-2">
                    {[['RMSE', `${model.metrics.rmse.toFixed(2)} °C`], ['MAE', `${model.metrics.mae.toFixed(2)} °C`], ['R²', model.metrics.r2.toFixed(2)]].map(([k, v]) => <div key={k} className="rounded-lg bg-surface-2 p-2.5 text-center"><p className="text-[11px] text-fg-2">{k}</p><p className="font-semibold">{v}</p></div>)}
                  </div>
                  {model.skill ? (
                    <div className="space-y-1.5 text-xs text-fg-2">
                      <p>Compared with simple forecasts from the same starting points:</p>
                      {(['seasonal_naive', 'climatology'] as const).map((b) => model.baseline?.[b] && (
                        <p key={b} className="flex items-center justify-between gap-2">
                          <span>{b === 'seasonal_naive' ? 'Repeat last year' : 'Long-term monthly average'}: {model.baseline[b].rmse.toFixed(2)} °C</span>
                          <Badge tone={model.skill[b] > 0.02 ? 'success' : model.skill[b] >= -0.02 ? 'neutral' : 'warning'}>
                            {model.skill[b] > 0.02 ? `${(model.skill[b] * 100).toFixed(0)}% lower error` : model.skill[b] >= -0.02 ? 'about equal' : `${(-model.skill[b] * 100).toFixed(0)}% higher error`}
                          </Badge>
                        </p>
                      ))}
                      {model.interval?.coverage_95_backtest != null && <p>The 95% range contained {(model.interval.coverage_95_backtest * 100).toFixed(0)}% of real outcomes in testing.</p>}
                    </div>
                  ) : model.baseline?.seasonal_naive && (
                    <p className="text-xs text-fg-2">Seasonal-naive baseline RMSE {model.baseline.seasonal_naive.rmse.toFixed(2)} °C — the model is {model.metrics.rmse < model.baseline.seasonal_naive.rmse ? <Badge tone="success">better</Badge> : <Badge tone="warning">not better</Badge>} than repeating last year.</p>
                  )}
                  <p className="text-xs text-fg-2">Validation: {model.validation?.method}{model.validation?.folds ? `, ${model.validation.folds} starting points × ${model.validation.test_months} months` : `, test from ${model.validation?.split_date} (${model.validation?.test_months} months)`}. Trained on {fmtNum(model.training?.rows)} months.</p>
                </div>
              )}
              {pred.data && (
                <div className="mt-5 max-h-72 overflow-y-auto">
                  <Table><thead><tr><th>Month</th><th className="text-right">Forecast</th><th className="text-right">95% range</th></tr></thead>
                    <tbody>{pred.data.forecast.map((f: any) => <tr key={f.date}><td className="text-xs">{f.date.slice(0, 7)}</td><td className="text-right">{f.predicted_c.toFixed(1)}</td><td className="text-right text-xs text-fg-2">{f.lower_c.toFixed(1)} – {f.upper_c.toFixed(1)}</td></tr>)}</tbody></Table>
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </>
  )
}
