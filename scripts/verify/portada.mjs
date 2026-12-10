// Dibuja la carta de la portada (frontend/public/img/carta.jpg y carta-ancha.jpg) con datos reales: el mapa publicado y la red vial
// publicada (solo lectura, con la clave pública) y el agua y la línea de costa de OpenStreetMap (ODbL).
//   VITE_SUPABASE_URL=… VITE_SUPABASE_PUBLISHABLE_KEY=… node portada.mjs
import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const { VITE_SUPABASE_URL: URL_, VITE_SUPABASE_PUBLISHABLE_KEY: KEY } = process.env
if (!URL_ || !KEY) throw new Error('Faltan VITE_SUPABASE_URL y VITE_SUPABASE_PUBLISHABLE_KEY')
const headers = { apikey: KEY, authorization: `Bearer ${KEY}`, 'content-type': 'application/json' }
const rpc = async (name, body = {}) => {
  const response = await fetch(`${URL_}/rest/v1/rpc/${name}`, { method: 'POST', headers, body: JSON.stringify(body) })
  if (!response.ok) throw new Error(`${name}: ${response.status}`)
  return response.json()
}

const map = await rpc('published_map')
const image = await fetch(`${URL_}/storage/v1/object/${map.bucket}/${map.preview_path}`, { headers })
if (!image.ok) throw new Error(`imagen: ${image.status}`)
const classes = Buffer.from(await image.arrayBuffer()).toString('base64')
const [west, south, east, north] = map.preview_bounds

const roads = []
const layer = (await rpc('published_layers')).find((l) => l.category === 'road_network')
for (let after = -1; layer && after !== null;) {
  const page = await rpc('published_layer_geojson', { p_version: layer.version_id, p_after: after })
  roads.push(...page.features)
  after = page.next
}

// Dos encuadres: cuadrado para el teléfono y apaisado, con la ciudad a la izquierda, para el escritorio.
const cx = (west + east) / 2
const cy = (south + north) / 2
const square = Math.max(east - west, north - south) * 1.3
const tall = (north - south) * 1.12
const FRAMES = [
  { file: 'carta.jpg', width: 1800, height: 1800, w: cx - square / 2, n: cy + square / 2, scale: 1800 / square },
  { file: 'carta-ancha.jpg', width: 2400, height: 1300, w: cx - 0.29 * 2400 / (1300 / tall), n: cy + tall / 2, scale: 1300 / tall }
]

const bbox = `${south - 0.07},${west - 0.12},${north + 0.07},${east + 0.2}`
const overpass = await fetch('https://overpass-api.de/api/interpreter', {
  method: 'POST',
  headers: { 'content-type': 'application/x-www-form-urlencoded', 'user-agent': 'map-render-client/1.0' },
  body: new URLSearchParams({ data: `[out:json][timeout:60];(way["natural"="coastline"](${bbox});way["natural"="water"](${bbox});relation["natural"="water"](${bbox}););out geom;` })
})
if (!overpass.ok) throw new Error(`overpass: ${overpass.status}`)
const { elements } = await overpass.json()

const same = (a, b) => a.lat === b.lat && a.lon === b.lon
function join(ways) {
  const rest = ways.map((w) => [...w])
  const chains = []
  while (rest.length) {
    let chain = rest.pop()
    for (let grew = true; grew;) {
      grew = false
      for (let i = 0; i < rest.length; i++) {
        const way = rest[i]
        if (same(chain.at(-1), way[0])) chain = chain.concat(way.slice(1))
        else if (same(chain[0], way.at(-1))) chain = way.concat(chain.slice(1))
        else if (same(chain.at(-1), way.at(-1))) chain = chain.concat([...way].reverse().slice(1))
        else if (same(chain[0], way[0])) chain = [...way].reverse().concat(chain.slice(1))
        else continue
        rest.splice(i, 1)
        grew = true
        break
      }
    }
    chains.push(chain)
  }
  return chains
}
function draw({ width, height, w, n, scale }) {
const x = (lon) => (lon - w) * scale
const y = (lat) => (n - lat) * scale
const box = { w, n, e: w + width / scale, s: n - height / scale }
const path = (points) => points.map((p, i) => `${i ? 'L' : 'M'}${x(p.lon).toFixed(1)} ${y(p.lat).toFixed(1)}`).join('')

// El mar queda al norte de la costa: cada cadena se cierra por arriba.
const coast = join(elements.filter((e) => e.type === 'way' && e.tags?.natural === 'coastline').map((e) => e.geometry))
const sea = coast.map((chain) => `${path(chain)}L${x(chain.at(-1).lon)} -50L${x(chain[0].lon)} -50Z`).join('')
const lakes = elements.filter((e) => e.type === 'way' && e.tags?.natural === 'water').map((e) => `${path(e.geometry)}Z`)
const rivers = elements.filter((e) => e.type === 'relation').map((r) => {
  const rings = join((r.members || []).filter((m) => m.type === 'way' && m.geometry).map((m) => m.geometry))
  return rings.map((ring) => `${path(ring)}Z`).join('')
})
const lines = roads.flatMap((f) => (f.geometry.type === 'LineString' ? [f.geometry.coordinates] : f.geometry.coordinates))
  .map((line) => path(line.map(([lon, lat]) => ({ lon, lat })))).join('')

const ticks = []
for (let v = Math.ceil(box.w / 0.02) * 0.02; v < box.e; v += 0.02) ticks.push(`<path d="M${x(v)} 0V${height}"/>`)
for (let v = Math.ceil(box.s / 0.02) * 0.02; v < box.n; v += 0.02) ticks.push(`<path d="M0 ${y(v)}H${width}"/>`)

return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
<rect width="${width}" height="${height}" fill="#F4C85A"/>
<path d="${sea}" fill="#8FD8D2"/>
${[...rivers, ...lakes].map((d) => `<path d="${d}" fill="#8FD8D2" fill-rule="evenodd" stroke="#0E1B2C" stroke-width="1.4"/>`).join('')}
${coast.map((c) => `<path d="${path(c)}" fill="none" stroke="#0E1B2C" stroke-width="2.4"/>`).join('')}
<image href="data:image/png;base64,${classes}" x="${x(west)}" y="${y(north)}" width="${x(east) - x(west)}" height="${y(south) - y(north)}" preserveAspectRatio="none" style="image-rendering:pixelated"/>
<path d="${lines}" fill="none" stroke="#0E1B2C" stroke-width="1" opacity="0.32"/>
<g stroke="#0E1B2C" stroke-width="1" opacity="0.18">${ticks.join('')}</g>
<g fill="#0E1B2C" font-family="'Segoe UI', sans-serif" font-style="italic" font-weight="600" font-size="34" letter-spacing="2" text-anchor="middle">
<text x="${x(-79.708)}" y="${y(0.9905)}">Océano Pacífico</text>
<text transform="translate(${x(-79.6285)} ${y(0.931)}) rotate(-76)">Río Esmeraldas</text>
<text x="${x(-79.7105)}" y="${y(0.887)}">Río Teaone</text>
</g>
</svg>`

}

const out = fileURLToPath(new URL('../../frontend/public/img/', import.meta.url))
mkdirSync(out, { recursive: true })
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' })
try {
  for (const frame of FRAMES) {
    const page = await browser.newPage({ viewport: { width: frame.width, height: frame.height } })
    await page.setContent(`<style>body{margin:0}svg{display:block}</style>${draw(frame)}`)
    await page.screenshot({ path: `${out}${frame.file}`, type: 'jpeg', quality: 76 })
    await page.close()
  }
} finally {
  await browser.close()
}
console.log({ roads: roads.length, elements: elements.length, classesBox: map.preview_bounds, files: FRAMES.map((f) => f.file) })
