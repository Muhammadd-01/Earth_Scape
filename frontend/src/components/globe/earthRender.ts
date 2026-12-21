/**
 * Realistic globe renderer: an equirectangular "world texture" is painted once from the real Natural Earth
 * coastlines (world-atlas), then each frame every pixel of the visible sphere is mapped back to latitude/longitude
 * and shaded with the real sun direction (day/night, twilight, sun glint on water, limb darkening, air glow).
 *
 * The land colours are a stylised climate-zone palette by latitude with fixed relief noise: decoration, not a
 * land-cover or cloud dataset. Station positions are drawn separately from source coordinates.
 */
import { geoEquirectangular, geoPath, type GeoPermissibleObjects } from 'd3-geo'

const TW = 2048
const TH = 1024

// Land colour by latitude for each hemisphere: ice, tundra, boreal forest, temperate, dry subtropics/deserts,
// savanna, tropical forest.
const ZONES: [number, string][] = [
  [90, '#F6F8FA'], [73, '#E4EAEC'], [67, '#929278'], [60, '#426442'], [52, '#4A7040'], [43, '#608446'],
  [36, '#968C5C'], [29, '#CEAC70'], [21, '#D4B47C'], [15, '#969258'], [9, '#346E32'], [0, '#2C682E'],
  [-10, '#3E7434'], [-18, '#928C52'], [-25, '#C4A26C'], [-32, '#8C8C56'], [-40, '#567C44'], [-48, '#68825C'],
  [-56, '#A8AFA3'], [-62, '#F0F4F7'], [-90, '#F6F8FA'],
]

export interface EarthTexture { rgb: Uint8ClampedArray; water: Uint8Array }

/** Deterministic value noise (fixed to geography, so relief rotates with the globe). */
function hash(x: number, y: number) {
  let h = (x * 374761393 + y * 668265263) | 0
  h = Math.imul(h ^ (h >>> 13), 1274126177)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967295
}
function vnoise(x: number, y: number) {
  const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf)
  const a = hash(xi, yi), b = hash(xi + 1, yi), c = hash(xi, yi + 1), d = hash(xi + 1, yi + 1)
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v
}

export function buildEarthTexture(land: GeoPermissibleObjects): EarthTexture | null {
  const cv = document.createElement('canvas')
  cv.width = TW; cv.height = TH
  const ctx = cv.getContext('2d', { willReadFrequently: true })
  if (!ctx) return null
  const proj = geoEquirectangular().scale(TW / (2 * Math.PI)).translate([TW / 2, TH / 2]).precision(0.1)
  const path = geoPath(proj, ctx)

  // Ocean: deep blue, a little lighter and greener in the tropics
  const ocean = ctx.createLinearGradient(0, 0, 0, TH)
  ocean.addColorStop(0, '#0B2F55'); ocean.addColorStop(0.25, '#0D3C6A'); ocean.addColorStop(0.5, '#105A8E')
  ocean.addColorStop(0.75, '#0D3C6A'); ocean.addColorStop(1, '#0B2F55')
  ctx.fillStyle = ocean; ctx.fillRect(0, 0, TW, TH)
  // Arctic sea ice (north of ~80°N)
  const ice = ctx.createLinearGradient(0, 0, 0, TH * 0.07)
  ice.addColorStop(0, 'rgba(236,243,248,1)'); ice.addColorStop(0.7, 'rgba(226,237,244,.85)'); ice.addColorStop(1, 'rgba(226,237,244,0)')
  ctx.fillStyle = ice; ctx.fillRect(0, 0, TW, TH * 0.07)
  // Shallow coastal shelf
  ctx.beginPath(); path(land)
  ctx.strokeStyle = 'rgba(70,170,196,.55)'; ctx.lineWidth = 6; ctx.lineJoin = 'round'; ctx.stroke()
  ctx.strokeStyle = 'rgba(90,190,205,.5)'; ctx.lineWidth = 2.5; ctx.stroke()

  // Water mask before land is painted (everything not land is water, including the shelf)
  const mask = document.createElement('canvas')
  mask.width = TW; mask.height = TH
  const mctx = mask.getContext('2d', { willReadFrequently: true })!
  mctx.fillStyle = '#000'; mctx.fillRect(0, 0, TW, TH)
  mctx.fillStyle = '#fff'; mctx.beginPath(); geoPath(proj, mctx)(land); mctx.fill()

  // Land: climate-zone gradient (latitude is linear in y in this projection)
  const zones = ctx.createLinearGradient(0, 0, 0, TH)
  for (const [lat, col] of ZONES) zones.addColorStop((90 - lat) / 180, col)
  ctx.fillStyle = zones; ctx.beginPath(); path(land); ctx.fill()

  const img = ctx.getImageData(0, 0, TW, TH)
  const m = mctx.getImageData(0, 0, TW, TH).data
  const rgb = img.data
  const water = new Uint8Array(TW * TH)
  for (let y = 0; y < TH; y++) {
    for (let x = 0; x < TW; x++) {
      const i = y * TW + x
      if (m[i * 4] < 128) { water[i] = 1; continue }
      // Relief: two octaves of noise, wrapping in longitude
      const n = 0.6 * vnoise(x / 22, y / 22) + 0.4 * vnoise(x / 6, y / 6)
      const k = 0.82 + 0.34 * n
      rgb[i * 4] *= k; rgb[i * 4 + 1] *= k; rgb[i * 4 + 2] *= k
    }
  }
  return { rgb, water }
}

/** Per-pixel geometry of a unit sphere rendered in an n×n box (static for a given n). */
export interface SphereGrid { n: number; idx: Uint32Array; X: Float32Array; Y: Float32Array; D: Float32Array }
export function sphereGrid(n: number): SphereGrid {
  const idx: number[] = [], X: number[] = [], Y: number[] = [], D: number[] = []
  for (let j = 0; j < n; j++) {
    const y = 1 - ((j + 0.5) / n) * 2
    for (let i = 0; i < n; i++) {
      const x = ((i + 0.5) / n) * 2 - 1
      const rr = x * x + y * y
      if (rr > 1) continue
      idx.push(j * n + i); X.push(x); Y.push(y); D.push(Math.sqrt(1 - rr))
    }
  }
  return { n, idx: Uint32Array.from(idx), X: Float32Array.from(X), Y: Float32Array.from(Y), D: Float32Array.from(D) }
}

const DEG = Math.PI / 180

/**
 * Shade the sphere into `out` (n×n RGBA). `rot` is the d3 projection rotation [λ, φ] in degrees and `sun` the
 * sub-solar point [lon, lat]. Mirrors d3's rotation so the vector overlay (markers) lines up exactly.
 */
export function renderEarth(tex: EarthTexture, g: SphereGrid, out: ImageData, rot: [number, number], sun: [number, number], nightLevel: number) {
  const o = out.data
  o.fill(0)
  const dl = rot[0] * DEG, cp = Math.cos(rot[1] * DEG), sp = Math.sin(rot[1] * DEG)
  // Sun as a geographic unit vector
  const sLon = sun[0] * DEG, sLat = sun[1] * DEG
  const sx = Math.cos(sLat) * Math.cos(sLon), sy = Math.cos(sLat) * Math.sin(sLon), sz = Math.sin(sLat)
  // Sun in view space (for the glint): apply the forward rotation
  const lx0 = Math.cos(sLat) * Math.cos(sLon + dl), ly0 = Math.cos(sLat) * Math.sin(sLon + dl)
  const vX = ly0, vY = sz * cp + lx0 * sp, vD = lx0 * cp - sz * sp
  // Half vector between sun and viewer (0,0,1)
  let hX = vX, hY = vY, hD = vD + 1
  const hl = Math.hypot(hX, hY, hD) || 1
  hX /= hl; hY /= hl; hD /= hl
  const { rgb, water } = tex
  const { idx, X, Y, D } = g
  for (let k = 0; k < idx.length; k++) {
    const xv = X[k], yv = Y[k], dv = D[k]
    // View -> rotated geo (x' = depth, y' = screen x, z' = screen y), then undo the φ tilt and λ spin
    const xr = dv * cp + yv * sp
    const zr = -dv * sp + yv * cp
    const yr = xv
    let lon = Math.atan2(yr, xr) - dl
    if (lon < -Math.PI) lon += 2 * Math.PI; else if (lon > Math.PI) lon -= 2 * Math.PI
    const lat = Math.asin(zr > 1 ? 1 : zr < -1 ? -1 : zr)
    const tx = Math.min(TW - 1, ((lon + Math.PI) / (2 * Math.PI) * TW) | 0)
    const ty = Math.min(TH - 1, ((Math.PI / 2 - lat) / Math.PI * TH) | 0)
    const ti = ty * TW + tx
    // Lighting from the real sun
    const cl = Math.cos(lat)
    const mu = cl * Math.cos(lon) * sx + cl * Math.sin(lon) * sy + Math.sin(lat) * sz
    const t = Math.min(1, Math.max(0, (mu + 0.1) / 0.28))
    const day = t * t * (3 - 2 * t)
    const lambert = mu > 0 ? 0.62 + 0.38 * mu : 0.62
    let light = nightLevel + (1 - nightLevel) * day * lambert
    light *= 0.7 + 0.3 * dv // limb darkening
    let r = rgb[ti * 4] * light, gr = rgb[ti * 4 + 1] * light, b = rgb[ti * 4 + 2] * light
    // Twilight: a warm tint along the terminator
    const tw = Math.max(0, 1 - Math.abs(mu) / 0.12) * 0.35
    r += 70 * tw; gr += 30 * tw
    if (water[ti] && day > 0) {
      const nh = xv * hX + yv * hY + dv * hD
      if (nh > 0.9) {
        const sp2 = Math.pow(nh, 80) * 130 * day
        r += sp2; gr += sp2; b += sp2 * 0.9
      }
    }
    // Atmospheric scattering towards the limb
    const a = (1 - dv) * (1 - dv) * (1 - dv) * (0.35 + 0.65 * day)
    r = r * (1 - a) + 120 * a; gr = gr * (1 - a) + 185 * a; b = b * (1 - a) + 255 * a
    const p = idx[k] * 4
    o[p] = r; o[p + 1] = gr; o[p + 2] = b; o[p + 3] = 255
  }
}
