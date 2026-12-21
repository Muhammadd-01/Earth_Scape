export const fmtNum = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : v.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits })

export const fmtCompact = (v: number | null | undefined) =>
  v === null || v === undefined ? '—' : Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(v)

export const fmtBytes = (b: number | null | undefined) => {
  if (b === null || b === undefined) return '—'
  const u = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  let v = b
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++ }
  return `${v.toFixed(v >= 10 || i === 0 ? 0 : 1)} ${u[i]}`
}

export const fmtDate = (s: string | null | undefined, withTime = false) => {
  if (!s) return '—'
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  return withTime
    ? d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: '2-digit' })
}

export const fmtRelative = (s: string | null | undefined) => {
  if (!s) return '—'
  const diff = (Date.now() - new Date(s).getTime()) / 1000
  if (diff < 60) return `${Math.max(0, Math.round(diff))}s ago`
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`
  return fmtDate(s)
}

export const fmtDuration = (s: number | null | undefined) => {
  if (s === null || s === undefined) return '—'
  if (s < 60) return `${s.toFixed(1)} s`
  const m = Math.floor(s / 60)
  return `${m} min ${Math.round(s % 60)} s`
}

export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** Categorical palette: sun, sea, sand first. Theme-aware CSS variables (defined in index.css) keep lines visible on both canvases. */
export const SERIES = ['var(--es-s1)', 'var(--es-s2)', 'var(--es-s3)', 'var(--es-s4)', 'var(--es-s5)', 'var(--es-s6)', 'var(--es-s7)', 'var(--es-s8)', 'var(--es-s9)', 'var(--es-s10)', 'var(--es-s11)']

/** Diverging temperature scale: deep sea → sea surface → sand → sun → ember. */
export function tempColor(v: number | null | undefined, min = -10, max = 30) {
  if (v === null || v === undefined) return 'transparent'
  const t = Math.max(0, Math.min(1, (v - min) / (max - min)))
  const stops = [[38, 92, 160], [86, 184, 232], [227, 207, 164], [255, 183, 43], [255, 120, 70], [196, 48, 58]]
  const p = t * (stops.length - 1)
  const i = Math.min(stops.length - 2, Math.floor(p))
  const f = p - i
  const c = stops[i].map((a, k) => Math.round(a + (stops[i + 1][k] - a) * f))
  return `rgb(${c[0]},${c[1]},${c[2]})`
}

export const SEVERITY_COLOR: Record<string, string> = {
  info: 'var(--es-info)', low: 'var(--es-sand)', medium: 'var(--es-warning)', high: '#EE6A3F', critical: 'var(--es-critical)',
}
