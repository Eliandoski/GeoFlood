// Comprueba que el visor público dibuje una capa publicada, con las respuestas de Supabase
// SIMULADAS en el navegador: no escribe ni publica nada. Requiere `npm run serve` en marcha.
//   BASE_URL=http://localhost:4173 node visor.mjs
import assert from 'node:assert/strict'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const BASE = (process.env.BASE_URL || 'http://localhost:4173').replace(/\/$/, '')
const OUT = process.env.OUT_DIR || fileURLToPath(new URL('./salida', import.meta.url))
mkdirSync(OUT, { recursive: true })

const layer = {
  version_id: '00000000-0000-4000-8000-000000000001', layer_name: 'Capa simulada para la prueba', category: 'perimeter',
  version_number: 3, source_name: 'Fuente simulada', source_organization: 'Prueba', source_url: 'https://example.org/fuente',
  source_date: '2026-11-01', license_terms: 'Condiciones simuladas', published_at: '2026-11-20T12:00:00Z', feature_count: 2, extent_wgs84: null
}
const square = (w) => ({ type: 'Feature', properties: { index: 0 }, geometry: { type: 'Polygon', coordinates: [[[w, 0.955], [w + 0.012, 0.955], [w + 0.012, 0.972], [w, 0.972], [w, 0.955]]] } })

const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' })
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 900 } })
  const errors = []
  const asked = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  const reply = (route, body) => route.fulfill({ status: 200, contentType: 'application/json', headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*' }, body: JSON.stringify(body) })
  await page.route('**/rest/v1/rpc/published_layers', (route) => reply(route, [layer]))
  await page.route('**/rest/v1/rpc/published_layer_geojson', (route) => {
    if (route.request().method() !== 'POST') return reply(route, {})
    const { p_after: after } = route.request().postDataJSON()
    asked.push(after)
    // Dos páginas, como entrega la base una capa densa.
    return reply(route, after === -1 ? { type: 'FeatureCollection', next: 0, features: [square(-79.662)] } : { type: 'FeatureCollection', next: null, features: [square(-79.645)] })
  })
  await page.goto(`${BASE}/mapa`)
  await page.getByText(layer.layer_name).waitFor()
  await page.locator('.leaflet-overlay-pane path').nth(1).waitFor()
  assert.deepEqual(asked, [-1, 0])
  await page.getByText('Fuente y condiciones de uso').click()
  await page.getByText('Condiciones simuladas').waitFor()
  await page.screenshot({ path: join(OUT, '8-visor-simulado.png') })
  await page.getByRole('checkbox').uncheck()
  await page.locator('.leaflet-overlay-pane path').first().waitFor({ state: 'detached' })
  await page.getByRole('checkbox').check()
  await page.locator('.leaflet-overlay-pane path').nth(1).waitFor()
  assert.deepEqual(errors, [])
  console.log('OK: el visor público lista, dibuja por páginas, oculta y vuelve a mostrar una capa publicada (respuestas simuladas)')
} finally {
  await browser.close()
}
