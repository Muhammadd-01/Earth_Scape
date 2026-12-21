import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { geoDistance, geoOrthographic, geoPath, type GeoPermissibleObjects } from 'd3-geo'
import { buildEarthTexture, renderEarth, sphereGrid, type EarthTexture, type SphereGrid } from './earthRender'
import { feature } from 'topojson-client'
import type { Topology } from 'topojson-specification'
import landTopo from 'world-atlas/land-110m.json'
import { Minus, Pause, Play, Plus, RotateCcw } from 'lucide-react'
import { tempColor } from '../../lib/format'

/** A point on the globe. Coordinates must come from source data; this component never invents them. */
export interface GlobePoint {
  id: string
  name: string
  lat: number
  lon: number
  /** Value used for colour (e.g. mean °C). Null renders a neutral marker. */
  value?: number | null
  detail?: string
}

interface Props {
  points?: GlobePoint[]
  selectedId?: string | null
  onSelect?: (id: string | null) => void
  autoRotate?: boolean
  showControls?: boolean
  colorRange?: [number, number]
  className?: string
  label?: string
}

const LAND = feature(landTopo as unknown as Topology, (landTopo as any).objects.land) as GeoPermissibleObjects
const DEFAULT_RANGE: [number, number] = [-5, 30]
const AUTO_SPEED = 4 // degrees of longitude per second
// The world texture is built once per page (about 100 ms) and shared by every globe.
let TEXTURE: EarthTexture | null | undefined
const earthTexture = () => (TEXTURE === undefined ? (TEXTURE = buildEarthTexture(LAND)) : TEXTURE)
const reducedMotion = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// ---- Realistic rendering helpers ---------------------------------------------------------------
/** Sub-solar point (where the sun is overhead) for a UTC time, using NOAA's solar-position approximations
 *  (declination and equation of time, accurate to a fraction of a degree). Drives the real day/night line. */
export function subsolarPoint(d = new Date()): [number, number] {
  const doy = (d.getTime() - Date.UTC(d.getUTCFullYear(), 0, 0)) / 864e5
  const g = (2 * Math.PI / 365) * (doy - 1 + (d.getUTCHours() - 12) / 24)
  const decl = 0.006918 - 0.399912 * Math.cos(g) + 0.070257 * Math.sin(g) - 0.006758 * Math.cos(2 * g)
    + 0.000907 * Math.sin(2 * g) - 0.002697 * Math.cos(3 * g) + 0.00148 * Math.sin(3 * g)
  const eqt = 229.18 * (0.000075 + 0.001868 * Math.cos(g) - 0.032077 * Math.sin(g) - 0.014615 * Math.cos(2 * g) - 0.040849 * Math.sin(2 * g))
  const utcMin = d.getUTCHours() * 60 + d.getUTCMinutes() + d.getUTCSeconds() / 60
  const lon = -(utcMin + eqt - 720) / 4
  return [((lon + 540) % 360) - 180, (decl * 180) / Math.PI]
}

function cssVar(name: string, fallback: string) {
  if (typeof window === 'undefined') return fallback
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback
}

export default function Globe({ points = [], selectedId = null, onSelect, autoRotate = true, showControls = true, colorRange = DEFAULT_RANGE, className, label }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [size, setSize] = useState(0)
  const [hover, setHover] = useState<{ p: GlobePoint; x: number; y: number } | null>(null)
  const [spinning, setSpinning] = useState(autoRotate && !reducedMotion())
  const [zoom, setZoom] = useState(1)

  // Mutable animation state kept outside React to render at 60 fps without re-rendering.
  const st = useRef({ rot: [-20, -18, 0] as [number, number, number], vel: [0, 0], drag: null as null | { x: number; y: number; rot: [number, number, number]; t: number; moved: boolean },
    tween: null as null | { from: [number, number]; to: [number, number]; t0: number; dur: number }, idleUntil: 0, scale: 1, visible: true, last: 0,
    sun: [0, 0] as [number, number], sunAt: -1e9, grid: null as null | SphereGrid, img: null as null | ImageData, buf: null as null | HTMLCanvasElement })
  const pointsRef = useRef(points)
  const selRef = useRef(selectedId)
  const spinRef = useRef(spinning)
  const zoomRef = useRef(zoom)
  const hoverRef = useRef<string | null>(null)
  // Keep the animation loop's view of props/state current without restarting it.
  useLayoutEffect(() => {
    pointsRef.current = points
    selRef.current = selectedId
    spinRef.current = spinning
    zoomRef.current = zoom
    hoverRef.current = hover?.p.id ?? null
  })

  // Size the canvas to its container.
  useEffect(() => {
    const el = wrapRef.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setSize(Math.floor(Math.min(e.contentRect.width, e.contentRect.height || e.contentRect.width))))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // Pause rendering while off-screen.
  useEffect(() => {
    const el = wrapRef.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(([e]) => { st.current.visible = e.isIntersecting })
    io.observe(el)
    return () => io.disconnect()
  }, [])

  const projection = useMemo(() => geoOrthographic().clipAngle(90).precision(0.6), [])

  const draw = useCallback((now: number) => {
    const canvas = canvasRef.current
    if (!canvas || !size) return
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    if (canvas.width !== size * dpr) { canvas.width = size * dpr; canvas.height = size * dpr }
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const s = st.current
    const r = (size / 2) * 0.86 * s.scale
    const c = size / 2
    projection.translate([c, c]).scale(r).rotate(s.rot)
    const path = geoPath(projection, ctx)
    const light = document.documentElement.dataset.theme === 'light'
    const accent = cssVar('--es-primary', '#FFB72B')

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, size, size)

    // Sun: real position for the current UTC time (recomputed once a minute).
    if (now - s.sunAt > 60_000) { s.sun = subsolarPoint(); s.sunAt = now }

    // Atmosphere halo
    const halo = ctx.createRadialGradient(c, c, r * 0.97, c, c, r * 1.2)
    halo.addColorStop(0, light ? 'rgba(80,160,230,.45)' : 'rgba(110,190,255,.5)')
    halo.addColorStop(0.4, light ? 'rgba(80,160,230,.12)' : 'rgba(86,170,240,.16)')
    halo.addColorStop(1, 'rgba(0,0,0,0)')
    ctx.fillStyle = halo
    ctx.beginPath(); ctx.arc(c, c, r * 1.2, 0, Math.PI * 2); ctx.fill()

    // The Earth itself: textured, lit per pixel by the real sun (see earthRender.ts)
    const tex = earthTexture()
    const n = Math.max(160, Math.min(520, Math.round(size * 0.86 * dpr)))
    if (tex) {
      if (!s.grid || s.grid.n !== n) {
        s.grid = sphereGrid(n)
        s.img = new ImageData(n, n)
        s.buf = document.createElement('canvas'); s.buf.width = n; s.buf.height = n
      }
      renderEarth(tex, s.grid, s.img!, [s.rot[0], s.rot[1]], s.sun, light ? 0.3 : 0.16)
      s.buf!.getContext('2d')!.putImageData(s.img!, 0, 0)
      ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'
      ctx.drawImage(s.buf!, c - r, c - r, r * 2, r * 2)
    } else {
      ctx.fillStyle = '#0D3C6A'; ctx.beginPath(); path({ type: 'Sphere' }); ctx.fill()
    }

    // Rim light
    ctx.beginPath(); path({ type: 'Sphere' })
    ctx.strokeStyle = light ? 'rgba(60,150,220,.55)' : 'rgba(150,215,255,.5)'; ctx.lineWidth = 1.2; ctx.stroke()

    // Station markers (front hemisphere only)
    const center: [number, number] = [-s.rot[0], -s.rot[1]]
    const pulse = reducedMotion() ? 0 : (now / 1800) % 1
    const sel = selRef.current
    const [lo, hi] = colorRange
    for (const p of pointsRef.current) {
      if (geoDistance([p.lon, p.lat], center) > Math.PI / 2 - 0.02) continue
      const xy = projection([p.lon, p.lat])
      if (!xy) continue
      const col = p.value == null ? accent : tempColor(p.value, lo, hi)
      const isSel = p.id === sel
      const isHover = p.id === hoverRef.current
      const base = isSel ? 6 : isHover ? 5.5 : 4
      if (pulse || isSel) {
        const pr = base + (isSel ? 16 : 10) * (pulse || 0.5)
        ctx.beginPath(); ctx.arc(xy[0], xy[1], pr, 0, Math.PI * 2)
        ctx.strokeStyle = col; ctx.globalAlpha = (1 - (pulse || 0.5)) * (isSel ? 0.9 : 0.55); ctx.lineWidth = 1.5; ctx.stroke()
        ctx.globalAlpha = 1
      }
      ctx.beginPath(); ctx.arc(xy[0], xy[1], base + 2.5, 0, Math.PI * 2)
      ctx.fillStyle = light ? 'rgba(10,37,64,.78)' : 'rgba(4,24,43,.8)'; ctx.fill()
      ctx.beginPath(); ctx.arc(xy[0], xy[1], base, 0, Math.PI * 2)
      ctx.fillStyle = col; ctx.shadowColor = col; ctx.shadowBlur = isSel ? 18 : 10; ctx.fill(); ctx.shadowBlur = 0
      if (isSel) {
        ctx.font = '600 12px Inter, Segoe UI, sans-serif'
        const w = ctx.measureText(p.name).width + 16
        const lx = Math.min(Math.max(xy[0] + 12, 4), size - w - 4), ly = xy[1] - 30
        ctx.fillStyle = light ? 'rgba(255,253,248,.96)' : 'rgba(6,32,56,.92)'
        ctx.strokeStyle = accent; ctx.lineWidth = 1
        ctx.beginPath(); ctx.roundRect(lx, ly, w, 22, 7); ctx.fill(); ctx.stroke()
        ctx.fillStyle = light ? '#0A2540' : '#F5EFE3'; ctx.fillText(p.name, lx + 8, ly + 15)
      }
    }
  }, [size, projection, colorRange])

  // Animation loop
  useEffect(() => {
    let raf = 0
    const tick = (now: number) => {
      const s = st.current
      const dt = Math.min(0.05, s.last ? (now - s.last) / 1000 : 0)
      s.last = now
      if (s.visible && !document.hidden) {
        if (s.tween) {
          const k = Math.min(1, (now - s.tween.t0) / s.tween.dur)
          const e = 1 - Math.pow(1 - k, 3)
          let dl = s.tween.to[0] - s.tween.from[0]
          dl = ((dl + 540) % 360) - 180
          s.rot = [s.tween.from[0] + dl * e, s.tween.from[1] + (s.tween.to[1] - s.tween.from[1]) * e, 0]
          if (k >= 1) s.tween = null
        } else if (!s.drag) {
          if (Math.abs(s.vel[0]) + Math.abs(s.vel[1]) > 0.01) {
            s.rot = [s.rot[0] + s.vel[0], Math.max(-80, Math.min(80, s.rot[1] + s.vel[1])), 0]
            s.vel = [s.vel[0] * 0.94, s.vel[1] * 0.94]
          } else if (spinRef.current && now > s.idleUntil) {
            s.rot = [s.rot[0] + AUTO_SPEED * dt, s.rot[1], 0]
          }
        }
        s.scale += (zoomRef.current - s.scale) * 0.15
        draw(now)
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [draw])

  // Fly to the selected point.
  useEffect(() => {
    const p = points.find((x) => x.id === selectedId)
    if (!p) return
    const s = st.current
    s.tween = { from: [s.rot[0], s.rot[1]], to: [-p.lon, Math.max(-60, Math.min(60, -p.lat))], t0: performance.now(), dur: reducedMotion() ? 1 : 1100 }
    s.vel = [0, 0]
    s.idleUntil = performance.now() + 6000
  }, [selectedId, points])

  const hitTest = (x: number, y: number) => {
    const s = st.current
    const center: [number, number] = [-s.rot[0], -s.rot[1]]
    let best: { p: GlobePoint; d: number; xy: [number, number] } | null = null
    for (const p of pointsRef.current) {
      if (geoDistance([p.lon, p.lat], center) > Math.PI / 2) continue
      const xy = projection([p.lon, p.lat])
      if (!xy) continue
      const d = Math.hypot(xy[0] - x, xy[1] - y)
      if (d < 14 && (!best || d < best.d)) best = { p, d, xy }
    }
    return best
  }

  const local = (e: React.PointerEvent) => {
    const rect = canvasRef.current!.getBoundingClientRect()
    return { x: e.clientX - rect.left, y: e.clientY - rect.top }
  }

  const onPointerDown = (e: React.PointerEvent) => {
    const { x, y } = local(e)
    const s = st.current
    s.drag = { x, y, rot: [...s.rot] as [number, number, number], t: performance.now(), moved: false }
    s.tween = null; s.vel = [0, 0]
    ;(e.target as HTMLElement).setPointerCapture(e.pointerId)
  }
  const onPointerMove = (e: React.PointerEvent) => {
    const { x, y } = local(e)
    const s = st.current
    if (s.drag) {
      const k = 90 / (projection.scale() || 1)
      const dx = x - s.drag.x, dy = y - s.drag.y
      if (Math.abs(dx) + Math.abs(dy) > 3) s.drag.moved = true
      const prev = s.rot
      s.rot = [s.drag.rot[0] + dx * k, Math.max(-80, Math.min(80, s.drag.rot[1] - dy * k)), 0]
      s.vel = [s.rot[0] - prev[0], s.rot[1] - prev[1]]
      s.idleUntil = performance.now() + 4000
      return
    }
    const h = hitTest(x, y)
    setHover(h ? { p: h.p, x: h.xy[0], y: h.xy[1] } : null)
  }
  const onPointerUp = (e: React.PointerEvent) => {
    const s = st.current
    const drag = s.drag
    s.drag = null
    if (drag && !drag.moved) {
      const { x, y } = local(e)
      const h = hitTest(x, y)
      onSelect?.(h ? h.p.id : null)
    }
  }
  const onKeyDown = (e: React.KeyboardEvent) => {
    const s = st.current
    const step = 10
    const map: Record<string, [number, number]> = { ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }
    const d = map[e.key]
    if (d) {
      e.preventDefault()
      s.tween = { from: [s.rot[0], s.rot[1]], to: [s.rot[0] + d[0], Math.max(-80, Math.min(80, s.rot[1] + d[1]))], t0: performance.now(), dur: 250 }
      s.idleUntil = performance.now() + 4000
    } else if (e.key === '+' || e.key === '=') setZoom((z) => Math.min(2.2, z + 0.2))
    else if (e.key === '-') setZoom((z) => Math.max(0.7, z - 0.2))
  }

  const ctlBtn = 'flex h-8 w-8 items-center justify-center rounded-lg border border-line bg-bg-2/80 text-fg-2 backdrop-blur transition hover:border-primary/60 hover:text-primary-2'
  return (
    <div ref={wrapRef} className={`relative aspect-square w-full select-none ${className ?? ''}`}>
      <canvas
        ref={canvasRef}
        style={{ width: size, height: size, touchAction: 'none' }}
        className={`mx-auto block rounded-full outline-none ${hover ? 'cursor-pointer' : 'cursor-grab active:cursor-grabbing'}`}
        role="img"
        tabIndex={0}
        aria-label={label ?? `Interactive globe with ${points.length} stations. Drag or use arrow keys to rotate; plus and minus to zoom.`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerLeave={() => setHover(null)}
        onKeyDown={onKeyDown}
      />
      {hover && hover.p.id !== selectedId && (
        <div className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-lg border border-line bg-bg-2/95 px-2.5 py-1.5 text-xs shadow-lg backdrop-blur"
          style={{ left: hover.x, top: hover.y - 12 }}>
          <p className="font-semibold">{hover.p.name}</p>
          {hover.p.detail && <p className="text-fg-2">{hover.p.detail}</p>}
        </div>
      )}
      {showControls && (
        <div className="absolute bottom-2 right-2 flex flex-col gap-1.5">
          <button type="button" className={ctlBtn} aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(2.2, z + 0.2))}><Plus className="h-4 w-4" /></button>
          <button type="button" className={ctlBtn} aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.7, z - 0.2))}><Minus className="h-4 w-4" /></button>
          <button type="button" className={ctlBtn} aria-label={spinning ? 'Pause rotation' : 'Resume rotation'} onClick={() => setSpinning((v) => !v)}>
            {spinning ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          </button>
          <button type="button" className={ctlBtn} aria-label="Reset view" onClick={() => { setZoom(1); onSelect?.(null); const s = st.current; s.tween = { from: [s.rot[0], s.rot[1]], to: [-20, -18], t0: performance.now(), dur: 900 } }}>
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </div>
  )
}
