import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import { Area, AreaChart, CartesianGrid, Line, LineChart, XAxis, YAxis } from 'recharts'
import { Activity, Droplets, Gauge, Pause, Play, Radio, Square, Thermometer, Wind } from 'lucide-react'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtNum, fmtRelative, SERIES } from '../lib/format'
import { useWs, useWsListener } from '../lib/ws'
import { axisProps, ChartBox, ChartTooltip, gridProps } from '../components/charts'
import { Badge, Button, Card, EmptyState, Field, Input, Kpi, PageHeader, Select, Table } from '../components/ui'
import { useToast } from '../components/ui/toast'

interface StreamEvent { id: string; sensor_id: string; station_name?: string; region?: string; observed_at: string; received_at: string; tavg_c?: number; humidity_pct?: number; prcp_mm?: number; wind_ms?: number; pressure_hpa?: number; simulated: boolean; transport: string; quality_flags: string[]; injected_anomaly?: boolean }

export default function Monitoring() {
  const { can } = useAuth()
  const { status: wsStatus } = useWs()
  const qc = useQueryClient()
  const toast = useToast()
  const [minutes, setMinutes] = useState(15)
  const [paused, setPaused] = useState(false)
  const [showSim, setShowSim] = useState<'all' | 'real' | 'sim'>('all')
  const [events, setEvents] = useState<StreamEvent[]>([])
  const pausedRef = useRef(paused)
  pausedRef.current = paused

  const status = useQuery({ queryKey: ['stream-status'], queryFn: () => api.get<any>('/stream/status'), refetchInterval: 5000 })
  const recent = useQuery({ queryKey: ['stream-events', minutes], queryFn: () => api.get<StreamEvent[]>('/stream/events', { minutes, limit: 500 }) })
  const sensors = useQuery({ queryKey: ['sensors'], queryFn: () => api.get<any[]>('/stream/sensors'), refetchInterval: 10000 })
  const throughput = useQuery({ queryKey: ['throughput'], queryFn: () => api.get<any[]>('/stream/throughput', { minutes: 60 }), refetchInterval: 15000 })

  useEffect(() => { if (recent.data) setEvents(recent.data) }, [recent.data])
  useWsListener((m) => {
    if (m.channel === 'stream' && m.type === 'event' && !pausedRef.current) setEvents((prev) => [m.data, ...prev].slice(0, 500))
  }, [])

  const [interval, setIntervalS] = useState(2)
  const [anomalyP, setAnomalyP] = useState(0.02)
  const start = useMutation({ mutationFn: () => api.post('/stream/simulator/start', { interval_seconds: interval, anomaly_probability: anomalyP }),
    onSuccess: () => { toast.success('Simulator started', 'Generating SIMULATED sensor events'); qc.invalidateQueries({ queryKey: ['stream-status'] }) }, onError: (e) => toast.error('Could not start simulator', errorMessage(e)) })
  const stop = useMutation({ mutationFn: () => api.post<any>('/stream/simulator/stop'),
    onSuccess: (r) => { toast.success('Simulator stopped', r.flushed_to ? `Batch flushed to ${r.flushed_to}` : undefined); qc.invalidateQueries({ queryKey: ['stream-status'] }) } })

  const s = status.data
  const filtered = events.filter((e) => showSim === 'all' || (showSim === 'sim' ? e.simulated : !e.simulated))
  const latest = filtered[0]
  const chartData = [...filtered].reverse().slice(-240)
  const sensorIds = [...new Set(chartData.map((e) => e.sensor_id))].slice(0, 6)
  const byTime = chartData.map((e) => ({ t: new Date(e.received_at).toLocaleTimeString(), [e.sensor_id]: e.tavg_c }))

  return (
    <>
      <PageHeader title="Real-time Climate Monitoring" description="Sensor events flow through Kafka into the processing pipeline, alert engine and this dashboard over WebSockets."
        actions={<>
          <Badge tone={s?.kafka_connected ? 'success' : 'warning'}>{s?.kafka_connected ? `Kafka · ${s.kafka_topic}` : 'Kafka unavailable · in-process bus'}</Badge>
          <Badge tone={wsStatus === 'open' ? 'success' : 'warning'}>WebSocket {wsStatus}</Badge>
          <Button variant="secondary" size="sm" icon={paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />} onClick={() => setPaused((p) => !p)}>{paused ? 'Resume feed' : 'Pause feed'}</Button>
        </>} />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4 xl:grid-cols-6">
        <Kpi label="Ingestion rate" value={`${fmtNum(s?.events_per_minute)}/min`} icon={<Activity className="h-4 w-4" />} sub={`${fmtNum(s?.events_received)} events since start`} />
        <Kpi label="Latest event" value={s?.last_event_at ? fmtRelative(s.last_event_at) : '—'} icon={<Radio className="h-4 w-4" />} tone="info" sub={`${fmtNum(s?.events_rejected)} rejected by validation`} />
        <Kpi label="Temperature" value={latest?.tavg_c != null ? `${latest.tavg_c.toFixed(1)} °C` : '—'} icon={<Thermometer className="h-4 w-4" />} tone="warning" sub={latest?.station_name} />
        <Kpi label="Humidity" value={latest?.humidity_pct != null ? `${latest.humidity_pct.toFixed(0)} %` : '—'} icon={<Droplets className="h-4 w-4" />} tone="info" />
        <Kpi label="Wind" value={latest?.wind_ms != null ? `${latest.wind_ms.toFixed(1)} m/s` : '—'} icon={<Wind className="h-4 w-4" />} />
        <Kpi label="Pressure" value={latest?.pressure_hpa != null ? `${latest.pressure_hpa.toFixed(0)} hPa` : '—'} icon={<Gauge className="h-4 w-4" />} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Live temperature readings" subtitle="Most recent events per sensor (°C)"
          actions={<Select aria-label="Event source" value={showSim} onChange={(e) => setShowSim(e.target.value as any)} className="h-8 w-auto text-xs"><option value="all">All sources</option><option value="real">Real sensors only</option><option value="sim">Simulated only</option></Select>}>
          {chartData.length === 0 ? <EmptyState title="No stream events in this window" description={can('stream:control') ? 'Start the sensor simulator or POST readings to /api/stream/events.' : 'An administrator can start the sensor simulator.'} /> : (
            <ChartBox height={280}>
              <LineChart data={byTime} margin={{ left: -10, right: 8 }}>
                <CartesianGrid {...gridProps} /><XAxis dataKey="t" {...axisProps} minTickGap={40} /><YAxis {...axisProps} unit="°" />
                <ChartTooltip />
                {sensorIds.map((id, i) => <Line key={id} dataKey={id} stroke={SERIES[i]} dot={false} connectNulls isAnimationActive={false} strokeWidth={1.6} />)}
              </LineChart>
            </ChartBox>
          )}
          <p className="mt-2 text-[11px] text-fg-2">Simulated events are generated from each station's real monthly climatology and are never stored as observations.</p>
        </Card>
        <Card title="Simulator control" subtitle="Development & demonstration data source">
          {can('stream:control') ? (
            <div className="space-y-4">
              <p className="text-xs text-fg-2">Creates one SIMULATED sensor per real station (labelled <span className="font-mono">SIM-*</span>), publishing to Kafka every interval.</p>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Interval (s)" htmlFor="sim-i"><Input id="sim-i" type="number" min={0.2} max={60} step={0.5} value={interval} onChange={(e) => setIntervalS(+e.target.value)} /></Field>
                <Field label="Anomaly probability" htmlFor="sim-p"><Input id="sim-p" type="number" min={0} max={0.5} step={0.01} value={anomalyP} onChange={(e) => setAnomalyP(+e.target.value)} /></Field>
              </div>
              <div className="flex gap-2">
                <Button icon={<Play className="h-4 w-4" />} loading={start.isPending} onClick={() => start.mutate()} disabled={s?.simulator?.running}>Start</Button>
                <Button variant="secondary" icon={<Square className="h-4 w-4" />} loading={stop.isPending} onClick={() => stop.mutate()} disabled={!s?.simulator?.running}>Stop & flush</Button>
              </div>
              <div className="rounded-lg bg-surface-2 p-3 text-xs">
                <p>Status: <b>{s?.simulator?.running ? 'running' : 'stopped'}</b></p>
                {s?.simulator?.running && <p className="mt-1 text-fg-2">{s.simulator.sensors.length} sensors · every {s.simulator.interval_seconds}s</p>}
                <p className="mt-1 text-fg-2">Buffered for HDFS batch: {s?.buffered_for_hdfs ?? 0} (flushed every 60 s to raw/sensors/)</p>
              </div>
            </div>
          ) : <p className="text-sm text-fg-2">Only administrators can control the simulator.</p>}
          <div className="mt-5">
            <p className="mb-2 text-xs font-medium text-fg-2">Throughput (events/min, last hour)</p>
            <ChartBox height={110}><AreaChart data={(throughput.data ?? []).map((r) => ({ t: new Date(r.minute).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }), events: r.events }))}>
              <XAxis dataKey="t" hide /><YAxis hide /><ChartTooltip /><Area dataKey="events" stroke="var(--es-s1)" fill="var(--es-s1)" fillOpacity={0.25} isAnimationActive={false} /></AreaChart></ChartBox>
          </div>
        </Card>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Live activity feed" subtitle={paused ? 'Paused — new events are buffered on the server' : 'Newest first'}
          actions={<Select aria-label="Time range" value={minutes} onChange={(e) => setMinutes(+e.target.value)} className="h-8 w-auto text-xs"><option value={5}>Last 5 min</option><option value={15}>Last 15 min</option><option value={60}>Last hour</option><option value={1440}>Last 24 h</option></Select>}>
          <div className="max-h-[420px] overflow-y-auto">
            <Table>
              <thead><tr><th>Time</th><th>Sensor</th><th className="text-right">Temp</th><th className="text-right">RH</th><th className="text-right">Rain</th><th className="text-right">Wind</th><th>Flags</th></tr></thead>
              <tbody>
                <AnimatePresence initial={false}>
                  {filtered.slice(0, 120).map((e) => (
                    <motion.tr key={e.id} initial={{ opacity: 0, backgroundColor: 'rgba(22,160,133,0.18)' }} animate={{ opacity: 1, backgroundColor: 'rgba(0,0,0,0)' }} transition={{ duration: 0.8 }}>
                      <td className="whitespace-nowrap text-xs text-fg-2">{new Date(e.received_at).toLocaleTimeString()}</td>
                      <td className="text-xs"><span className="font-mono">{e.sensor_id}</span>{e.simulated && <Badge tone="warning" className="ml-1.5">SIMULATED</Badge>}</td>
                      <td className="text-right">{e.tavg_c?.toFixed(1) ?? '—'}</td><td className="text-right">{e.humidity_pct?.toFixed(0) ?? '—'}</td>
                      <td className="text-right">{e.prcp_mm?.toFixed(1) ?? '—'}</td><td className="text-right">{e.wind_ms?.toFixed(1) ?? '—'}</td>
                      <td className="text-xs">{e.injected_anomaly && <Badge tone="critical">injected spike</Badge>}{e.quality_flags?.map((f) => <Badge key={f} tone="warning">{f}</Badge>)}</td>
                    </motion.tr>
                  ))}
                </AnimatePresence>
              </tbody>
            </Table>
          </div>
        </Card>
        <Card title="Sensor status" subtitle="Online = event within the last 2 minutes">
          {sensors.data?.length === 0 && <EmptyState title="No sensors have reported yet" />}
          <ul className="space-y-2">
            {sensors.data?.map((x) => (
              <li key={x.sensor_id} className="flex items-center justify-between rounded-lg bg-surface-2 px-3 py-2 text-xs">
                <span className="flex min-w-0 items-center gap-2"><span className={`h-2 w-2 shrink-0 rounded-full ${x.online ? 'bg-success' : 'bg-fg-2/40'}`} /><span className="truncate font-mono">{x.sensor_id}</span></span>
                <span className="shrink-0 text-fg-2">{fmtRelative(x.last_seen_at)} · {fmtNum(x.event_count)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  )
}
