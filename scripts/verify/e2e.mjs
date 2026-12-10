// Verificación de extremo a extremo desde el navegador contra un proyecto Supabase real.
//
// Crea cuentas temporales, importa material SINTÉTICO (marcado como prueba, nunca público),
// comprueba permisos y al terminar borra sus cuentas, archivos y registros. La bitácora
// de auditoría se conserva.
//
// Variables: BASE_URL, API_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY,
//            OUT_DIR (capturas y archivos descargados), BROWSER_CHANNEL (msedge | chrome), KEEP_DATA=1
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { mkdirSync, statSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const need = (name) => process.env[name] || (() => { throw new Error(`Falta la variable ${name}`) })()
const BASE = need('BASE_URL').replace(/\/$/, '')
const API = need('API_URL').replace(/\/$/, '')
const SB = need('SUPABASE_URL').replace(/\/$/, '')
const PUBLIC_KEY = need('SUPABASE_PUBLISHABLE_KEY')
const SECRET = need('SUPABASE_SECRET_KEY')
const OUT = process.env.OUT_DIR || fileURLToPath(new URL('./salida', import.meta.url))
const SAMPLES = fileURLToPath(new URL('../../samples', import.meta.url))
const RUN = `E2E-${randomBytes(3).toString('hex')}`
mkdirSync(OUT, { recursive: true })

const results = []
async function check(name, fn) {
  try {
    await fn()
    results.push([true, name])
    console.log(`  OK    ${name}`)
  } catch (error) {
    results.push([false, name])
    console.log(`  FALLO ${name}\n        ${String(error.message).split('\n').slice(0, 6).join('\n        ')}`)
  }
}

// --- Supabase -----------------------------------------------------------------
const adminHeaders = { apikey: SECRET, ...(SECRET.startsWith('sb_') ? {} : { Authorization: `Bearer ${SECRET}` }) }
async function admin(path, { method = 'GET', body, headers = {} } = {}) {
  const response = await fetch(`${SB}${path}`, { method, headers: { ...adminHeaders, 'Content-Type': 'application/json', ...headers }, body: body ? JSON.stringify(body) : undefined })
  const text = await response.text()
  if (!response.ok) throw new Error(`${method} ${path} → ${response.status} ${text.slice(0, 300)}`)
  return text ? JSON.parse(text) : null
}
const users = {}
async function createUser(key, role) {
  const email = `${RUN.toLowerCase()}-${key}@geoflood.test`
  const password = `${randomBytes(18).toString('base64url')}aA1!`
  const user = await admin('/auth/v1/admin/users', { method: 'POST', body: { email, password, email_confirm: true, user_metadata: { full_name: `Cuenta de prueba ${key}` } } })
  users[key] = { id: user.id, email, password }
  if (role) await admin('/rest/v1/rpc/grant_role', { method: 'POST', body: { p_email: email, p_role: role } })
}
async function token(key) {
  const response = await fetch(`${SB}/auth/v1/token?grant_type=password`, { method: 'POST', headers: { apikey: PUBLIC_KEY, 'Content-Type': 'application/json' }, body: JSON.stringify({ email: users[key].email, password: users[key].password }) })
  assert.equal(response.status, 200, 'no se pudo iniciar sesión')
  return (await response.json()).access_token
}
const asUser = (jwt) => ({ apikey: PUBLIC_KEY, ...(jwt ? { Authorization: `Bearer ${jwt}` } : {}) })
const apiPost = (path, jwt, body) => fetch(`${API}${path}`, { method: 'POST', headers: { ...(jwt ? { Authorization: `Bearer ${jwt}` } : {}), 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
const storagePut = (path, jwt, extra = {}) => fetch(`${SB}/storage/v1/object/geodata/${path}`, { method: 'POST', headers: { ...asUser(jwt), 'Content-Type': 'text/plain', ...extra }, body: 'intento no autorizado' })
const versionRow = async (id) => (await admin(`/rest/v1/layer_versions?id=eq.${id}&select=*,layer_assets!layer_assets_layer_version_id_fkey(*),import_jobs(*)`))[0]

// --- Navegador ----------------------------------------------------------------
const consoleProblems = []
async function newPage(browser, viewport = { width: 1366, height: 900 }) {
  const context = await browser.newContext({ viewport, locale: 'es-EC', hasTouch: viewport.width < 600, isMobile: viewport.width < 600 })
  const page = await context.newPage()
  page.on('pageerror', (error) => consoleProblems.push(`pageerror: ${error.message}`))
  page.on('console', (message) => { if (message.type() === 'error') consoleProblems.push(message.text()) })
  page.setDefaultTimeout(30_000)
  return page
}
async function signIn(page, key) {
  await page.goto(`${BASE}/acceso`)
  await page.fill('#email', users[key].email)
  await page.fill('#password', users[key].password)
  await page.getByRole('button', { name: 'Ingresar', exact: true }).click()
  await page.waitForURL(/\/tecnico/)
}
async function importLayer(page, { category, name, file, path, expected = 'valid' }) {
  await page.goto(`${BASE}/tecnico/importar`)
  assert.equal(await page.inputValue('#category'), '', 'el tipo de capa no debe venir preseleccionado')
  await page.selectOption('#category', category)
  await page.fill('#layer_name', `${name} [${RUN}]`)
  await page.setInputFiles('#file', path || join(SAMPLES, file))
  await page.fill('#source_name', `Generador sintético ${RUN}`)
  await page.fill('#source_date', '2026-11-01')
  await page.fill('#license_terms', 'Material sintético de prueba, sin restricciones.')
  await page.check('#is_test_material')
  await page.getByRole('button', { name: 'Subir y validar' }).click()
  await page.waitForURL(/\/tecnico\/capas\/[0-9a-f-]{36}/, { timeout: 90_000 })
  const id = page.url().split('/').pop()
  await page.locator(`[data-status="${expected}"]`).first().waitFor({ timeout: 120_000 })
  return id
}
const noHorizontalScroll = async (page) => {
  const [scroll, width] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
  assert.ok(scroll <= width, `desplazamiento horizontal: ${scroll}px > ${width}px`)
}
const visibleText = (page, text) => page.getByText(text).first().waitFor({ state: 'visible' })

let browser
const ids = {}
try {
  console.log(`Ejecución ${RUN}`)
  await createUser('analista', 'analyst')
  await createUser('gestor', 'risk_manager')
  await createUser('datos', 'data_admin')
  await createUser('sinrol', null)
  browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' })
  const page = await newPage(browser)

  await check('Una cuenta técnica ingresa y ve el panel', async () => {
    await signIn(page, 'analista')
    await page.getByRole('heading', { name: 'Capas geoespaciales' }).waitFor()
  })

  await check('Perímetro: carga desde el navegador → validación → estado «Válida»', async () => {
    ids.perimeter = await importLayer(page, { category: 'perimeter', name: 'Perímetro sintético', file: 'PRUEBA_sintetica_perimetro.geojson' })
  })
  await check('Perímetro: metadatos visibles (CRS, cuadrícula de 12,5 m, SHA-256, material de prueba)', async () => {
    await visibleText(page, 'EPSG:32617')
    await visibleText(page, /dentro del perímetro/)
    await visibleText(page, /SHA-256 [0-9a-f]{64}/)
    await visibleText(page, 'Material de prueba')
    await visibleText(page, 'Máscara de la cuadrícula')
  })
  await check('Perímetro: se dibuja en el mapa', async () => {
    await page.locator('.leaflet-overlay-pane path').first().waitFor()
    await page.waitForTimeout(2500)
    await page.screenshot({ path: join(OUT, '1-perimetro-escritorio.png'), fullPage: true })
  })
  await check('Perímetro: sin botón de publicación para material de prueba', async () => {
    assert.equal(await page.getByRole('button', { name: 'Publicar en el visor' }).count(), 0)
  })
  await check('Perímetro: geometría, cuadrícula y archivos quedan vinculados en PostGIS', async () => {
    const row = await versionRow(ids.perimeter)
    assert.equal(row.status, 'valid')
    assert.equal(row.is_test_material, true)
    const kinds = row.layer_assets.map((a) => a.kind).sort()
    assert.deepEqual(kinds, ['grid_mask', 'original', 'processed_vector'])
    const original = row.layer_assets.find((a) => a.kind === 'original')
    assert.ok(row.layer_assets.filter((a) => a !== original).every((a) => a.derived_from === original.id))
    const features = await admin(`/rest/v1/layer_features?layer_version_id=eq.${ids.perimeter}&select=id`)
    assert.equal(features.length, 1)
    const grid = await admin(`/rest/v1/grids?perimeter_version_id=eq.${ids.perimeter}&select=*`)
    assert.equal(Number(grid[0].resolution_m), 12.5)
  })

  await check('Archivo de más de 6 MB: subida reanudable por partes y 12.000 entidades', async () => {
    const lines = Array.from({ length: 12_000 }, (_, i) => {
      const lon = -79.668 + (i % 120) * 0.0003
      const lat = 0.946 + Math.floor(i / 120) * 0.00033
      const coordinates = Array.from({ length: 24 }, (_, k) => [+(lon + k * 0.00001).toFixed(6), +(lat + (k % 3) * 0.00002).toFixed(6)])
      return { type: 'Feature', properties: { material_prueba: true, tramo: i }, geometry: { type: 'LineString', coordinates } }
    })
    const path = join(OUT, 'PRUEBA_sintetica_vias_grande.geojson')
    writeFileSync(path, JSON.stringify({ type: 'FeatureCollection', features: lines }))
    const size = statSync(path).size
    assert.ok(size > 6.5 * 1048576, `el archivo mide ${size} bytes`)
    const id = await importLayer(page, { category: 'road_network', name: 'Red vial sintética grande', path })
    const row = await versionRow(id)
    assert.equal(row.feature_count, 12_000)
    assert.equal(Number(row.layer_assets.find((a) => a.kind === 'original').size_bytes), size)
    await page.locator('.leaflet-overlay-pane canvas').first().waitFor({ timeout: 60_000 })
    ids.roads = id
    assert.equal(await page.getByText('No se pudo leer la geometría.').count(), 0)
    // Las páginas deben sumar todas las entidades, sin repetir ni saltar ninguna.
    const jwt = await token('analista')
    const seen = new Set()
    let after = -1
    do {
      const response = await fetch(`${SB}/rest/v1/rpc/layer_version_geojson`, { method: 'POST', headers: { ...asUser(jwt), 'Content-Type': 'application/json' }, body: JSON.stringify({ p_version: id, p_after: after }) })
      assert.equal(response.status, 200, await response.clone().text())
      const body = await response.json()
      body.features.forEach((f) => seen.add(f.properties.tramo))
      after = body.next
    } while (after != null)
    assert.equal(seen.size, 12_000)
  })

  await check('Capa inválida: se rechaza con la causa y no guarda geometrías', async () => {
    ids.invalid = await importLayer(page, { category: 'perimeter', name: 'Perímetro inválido', file: 'PRUEBA_invalida_autointerseccion.geojson', expected: 'invalid' })
    await visibleText(page, 'El archivo fue rechazado')
    await visibleText(page, /se cruza consigo mismo/)
    const border = await page.getByRole('alert').first().evaluate((el) => parseFloat(getComputedStyle(el).borderTopWidth))
    assert.ok(border > 0, 'el aviso de rechazo debe verse como aviso (estilos presentes en la compilación)')
    assert.equal(await page.locator('.leaflet-container').count(), 0, 'no debe mostrar mapa de un archivo rechazado')
    assert.equal((await admin(`/rest/v1/layer_features?layer_version_id=eq.${ids.invalid}&select=id`)).length, 0)
    await page.screenshot({ path: join(OUT, '2-rechazo.png'), fullPage: true })
  })

  await check('Ráster de elevación: metadatos originales y normalización a 12,5 m', async () => {
    ids.elevation = await importLayer(page, { category: 'elevation', name: 'Elevación sintética', file: 'PRUEBA_sintetica_elevacion.tif' })
    await visibleText(page, 'Ráster original')
    await visibleText(page, '-32768')
    await visibleText(page, '-9999 (float32)')
    await visibleText(page, 'Bilineal')
    const row = await versionRow(ids.elevation)
    assert.equal(row.normalization_status, 'done')
    assert.deepEqual(row.raster_metadata.nodata, [-32768])
    await page.waitForTimeout(1500)
    await page.screenshot({ path: join(OUT, '3-elevacion.png'), fullPage: true })
    for (const asset of row.layer_assets) {
      const response = await fetch(`${SB}/storage/v1/object/geodata/${asset.object_path}`, { headers: adminHeaders })
      assert.equal(response.status, 200)
      writeFileSync(join(OUT, asset.kind === 'original' ? 'elevacion_original.tif' : 'elevacion_normalizada.tif'), Buffer.from(await response.arrayBuffer()))
    }
  })

  await check('Ráster de precipitación y vector de cauces se importan', async () => {
    await importLayer(page, { category: 'precipitation', name: 'Lluvia sintética', file: 'PRUEBA_sintetica_precipitacion.tif' })
    ids.waterways = await importLayer(page, { category: 'waterways', name: 'Cauces sintéticos', file: 'PRUEBA_sintetica_cauces.geojson' })
    await visibleText(page, 'Entidades que tocan el perímetro')
  })

  await check('Variables: terreno, índices, distancias y densidades calculados desde el navegador', async () => {
    ids.satellite = await importLayer(page, { category: 'satellite', name: 'Sentinel sintético', file: 'PRUEBA_sintetica_sentinel2.tif' })
    await page.goto(`${BASE}/tecnico/variables`)
    await page.selectOption('#elevation', ids.elevation)
    await page.selectOption('#satellite', ids.satellite)
    await page.selectOption('#waterways', ids.waterways)
    await page.selectOption('#road_network', ids.roads)
    await page.getByRole('button', { name: 'Calcular variables' }).click()
    await page.waitForURL(/\/tecnico\/variables\/[0-9a-f-]{36}/, { timeout: 90_000 })
    const runId = page.url().split('/').pop()
    ids.run = runId
    await page.locator('[data-run-status="succeeded"]').first().waitFor({ timeout: 240_000 })
    await visibleText(page, 'Estadísticas dentro del perímetro')
    await visibleText(page, 'Material de prueba')
    await page.waitForFunction(() => document.querySelector('img.leaflet-image-layer')?.naturalWidth > 0)
    await page.getByRole('button', { name: 'Densidad vial', exact: true }).click()
    await page.waitForFunction(() => document.querySelector('img.leaflet-image-layer')?.naturalWidth > 0)
    await page.waitForTimeout(2000)
    await page.screenshot({ path: join(OUT, '9-variables.png'), fullPage: true })
    const run = (await admin(`/rest/v1/analysis_runs?id=eq.${runId}&select=*,run_variables(*),run_inputs(*)`))[0]
    assert.deepEqual(run.run_variables.map((v) => v.code).sort(), ['dens_drenaje', 'dens_vial', 'dist_cauces', 'dist_vias', 'elevacion', 'ndbi', 'ndvi', 'pendiente', 'spi', 'twi'])
    assert.equal(run.run_inputs.length, 4)
    await page.getByRole('button', { name: 'Índice topográfico de humedad (TWI)', exact: true }).click()
    await page.waitForFunction(() => document.querySelector('img.leaflet-image-layer')?.naturalWidth > 0)
    assert.equal(run.is_test_material, true)
    for (const variable of run.run_variables) {
      const response = await fetch(`${SB}/storage/v1/object/geodata/${variable.object_path}`, { headers: adminHeaders })
      assert.equal(response.status, 200)
      writeFileSync(join(OUT, `${variable.code}.tif`), Buffer.from(await response.arrayBuffer()))
      assert.ok(!(await fetch(`${SB}/storage/v1/object/geodata/${variable.object_path}`, { headers: asUser() })).ok)
    }
  })

  await check('Normalización repetible a solicitud desde la API', async () => {
    const response = await apiPost(`/v1/layer-versions/${ids.elevation}/normalize`, await token('analista'))
    assert.equal(response.status, 202, await response.text())
    for (let i = 0; i < 60; i++) {
      const row = await versionRow(ids.elevation)
      if (row.normalization_status === 'done' && row.layer_assets.filter((a) => a.kind === 'normalized_raster').length === 2) return
      assert.notEqual(row.normalization_status, 'failed', row.normalization_error)
      await new Promise((r) => setTimeout(r, 2000))
    }
    throw new Error('la normalización no terminó')
  })

  await check('Lista de capas (escritorio)', async () => {
    await page.goto(`${BASE}/tecnico`)
    await visibleText(page, /Cuadrícula de referencia/)
    await page.screenshot({ path: join(OUT, '4-lista.png'), fullPage: true })
  })

  await check('Móvil (390 px): lista, detalle, formulario y visor sin desplazamiento horizontal', async () => {
    const phone = await newPage(browser, { width: 390, height: 844 })
    await signIn(phone, 'analista')
    await visibleText(phone, /Cuadrícula de referencia/)
    await noHorizontalScroll(phone)
    await phone.goto(`${BASE}/tecnico/capas/${ids.elevation}`)
    await visibleText(phone, 'Estadísticas por banda del original')
    await noHorizontalScroll(phone)
    await phone.screenshot({ path: join(OUT, '5-detalle-movil.png'), fullPage: true })
    await phone.goto(`${BASE}/tecnico/importar`)
    await phone.locator('#file').waitFor()
    await noHorizontalScroll(phone)
    await phone.goto(`${BASE}/mapa`)
    await visibleText(phone, 'Capas publicadas')
    await noHorizontalScroll(phone)
    await phone.context().close()
  })

  await check('Cuenta de solo consulta: no puede importar (interfaz y API)', async () => {
    const reader = await newPage(browser)
    await signIn(reader, 'gestor')
    await visibleText(reader, /Cuadrícula de referencia/)
    assert.equal(await reader.getByRole('link', { name: 'Importar capa' }).count(), 0)
    await reader.goto(`${BASE}/tecnico/importar`)
    await visibleText(reader, 'Sin permiso para importar')
    await reader.screenshot({ path: join(OUT, '6-sin-permiso.png'), fullPage: true })
    const jwt = await token('gestor')
    const body = { category: 'perimeter', layer_name: `Intento ${RUN}`, source_name: `Generador sintético ${RUN}`, source_date: '2026-11-01', filename: 'x.geojson', size_bytes: 10 }
    assert.equal((await apiPost('/v1/imports', jwt, body)).status, 403)
    assert.equal((await apiPost(`/v1/layer-versions/${ids.elevation}/normalize`, jwt)).status, 403)
    assert.equal((await apiPost('/v1/variables', jwt, { waterways_version_id: ids.waterways })).status, 403)
    await reader.goto(`${BASE}/tecnico/variables/${ids.run}`)
    await visibleText(reader, 'Estadísticas dentro del perímetro')
    await reader.context().close()
  })

  await check('Cuenta sin rol: no ve capas, no importa y Storage rechaza su subida', async () => {
    const nobody = await newPage(browser)
    await signIn(nobody, 'sinrol')
    await visibleText(nobody, 'Tu cuenta no tiene un rol asignado')
    const jwt = await token('sinrol')
    assert.equal((await apiPost('/v1/imports', jwt, { category: 'perimeter', layer_name: 'Intento', source_name: 'Intento', source_date: '2026-11-01', filename: 'x.geojson', size_bytes: 10 })).status, 403)
    const rows = await (await fetch(`${SB}/rest/v1/layer_versions?select=id`, { headers: asUser(jwt) })).json()
    assert.deepEqual(rows, [])
    assert.ok(!(await storagePut(`uploads/${users.sinrol.id}/x/x.geojson`, jwt)).ok)
    await nobody.context().close()
  })

  await check('Storage: ni rutas sin registrar ni sobrescritura de originales', async () => {
    const jwt = await token('analista')
    assert.ok(!(await storagePut(`uploads/${users.analista.id}/inventada/x.geojson`, jwt)).ok)
    const row = await versionRow(ids.perimeter)
    assert.ok(!(await storagePut(row.upload_path, jwt, { 'x-upsert': 'true' })).ok)
    const removed = await fetch(`${SB}/storage/v1/object/geodata`, { method: 'DELETE', headers: { ...asUser(jwt), 'Content-Type': 'application/json' }, body: JSON.stringify({ prefixes: [row.upload_path] }) })
    const info = await fetch(`${SB}/storage/v1/object/info/geodata/${row.upload_path}`, { headers: adminHeaders })
    assert.equal(info.status, 200, `el original debe seguir existiendo (DELETE → ${removed.status})`)
  })

  await check('Escritura directa en la base bloqueada para una cuenta técnica', async () => {
    const jwt = await token('analista')
    const patch = await fetch(`${SB}/rest/v1/layer_versions?id=eq.${ids.perimeter}`, { method: 'PATCH', headers: { ...asUser(jwt), 'Content-Type': 'application/json' }, body: JSON.stringify({ status: 'failed' }) })
    assert.ok(!patch.ok, `PATCH → ${patch.status}`)
    const rpc = await fetch(`${SB}/rest/v1/rpc/publish_layer_version`, { method: 'POST', headers: { ...asUser(jwt), 'Content-Type': 'application/json' }, body: JSON.stringify({ p_actor: users.datos.id, p_version: ids.perimeter }) })
    assert.ok(!rpc.ok, `RPC → ${rpc.status}`)
  })

  await check('Publicación: solo con permiso y nunca para material de prueba', async () => {
    assert.equal((await apiPost(`/v1/layer-versions/${ids.perimeter}/publish`, await token('analista'))).status, 403)
    const response = await apiPost(`/v1/layer-versions/${ids.perimeter}/publish`, await token('datos'))
    assert.equal(response.status, 409)
    assert.match((await response.json()).error.message, /material de prueba/i)
  })

  await check('Sin cuenta: la API responde 401 y no se leen tablas ni archivos', async () => {
    assert.equal((await apiPost('/v1/imports', null, {})).status, 401)
    assert.ok(!(await fetch(`${SB}/rest/v1/layer_versions?select=id`, { headers: asUser() })).ok)
    const row = await versionRow(ids.perimeter)
    assert.ok(!(await fetch(`${SB}/storage/v1/object/geodata/${row.upload_path}`, { headers: asUser() })).ok)
    assert.ok(!(await fetch(`${SB}/storage/v1/object/public/geodata/${row.upload_path}`)).ok)
  })

  await check('Visor público sin cuenta: el material de prueba no aparece', async () => {
    const visitor = await newPage(browser)
    await visitor.goto(`${BASE}/mapa`)
    await visibleText(visitor, 'Capas publicadas')
    await visitor.waitForLoadState('networkidle')
    assert.equal(await visitor.getByText(RUN).count(), 0)
    const layers = await (await fetch(`${SB}/rest/v1/rpc/published_layers`, { method: 'POST', headers: { ...asUser(), 'Content-Type': 'application/json' }, body: '{}' })).json()
    assert.ok(!layers.some((l) => Object.values(ids).includes(l.version_id)))
    const geo = await (await fetch(`${SB}/rest/v1/rpc/published_layer_geojson`, { method: 'POST', headers: { ...asUser(), 'Content-Type': 'application/json' }, body: JSON.stringify({ p_version: ids.perimeter }) })).json()
    assert.equal(geo.features.length, 0)
    await visitor.screenshot({ path: join(OUT, '7-visor-publico.png'), fullPage: true })
    await visitor.context().close()
  })

  await check('Sin errores de JavaScript ni bloqueos de la política de contenido', async () => {
    // Las respuestas 4xx provocadas por las propias pruebas negativas no cuentan.
    const relevant = consoleProblems.filter((m) => !/Failed to load resource/.test(m))
    assert.deepEqual(relevant, [])
  })
} finally {
  await browser?.close()
  if (process.env.KEEP_DATA !== '1') await cleanup().catch((e) => console.error(`Limpieza incompleta (${RUN}):`, e.message))
}

async function cleanup() {
  const owners = Object.values(users).map((u) => u.id)
  if (!owners.length) return
  // Primero los cálculos de las cuentas temporales y sus archivos.
  const runs = await admin(`/rest/v1/analysis_runs?requested_by=in.(${owners.join(',')})&select=id,run_variables(object_path,preview_path)`)
  const runPaths = runs.flatMap((r) => r.run_variables.flatMap((v) => [v.object_path, v.preview_path]))
  if (runPaths.length) await admin('/storage/v1/object/geodata', { method: 'DELETE', body: { prefixes: runPaths } })
  if (runs.length) await admin(`/rest/v1/analysis_runs?id=in.(${runs.map((r) => r.id).join(',')})`, { method: 'DELETE' })
  const versions = await admin(`/rest/v1/layer_versions?created_by=in.(${owners.join(',')})&select=id,upload_path,layer_assets!layer_assets_layer_version_id_fkey(object_path)`)
  const paths = [...new Set(versions.flatMap((v) => [v.upload_path, ...v.layer_assets.map((a) => a.object_path)]))]
  if (paths.length) await admin('/storage/v1/object/geodata', { method: 'DELETE', body: { prefixes: paths } })
  if (versions.length) await admin(`/rest/v1/layer_versions?id=in.(${versions.map((v) => v.id).join(',')})`, { method: 'DELETE' })
  await admin(`/rest/v1/layers?name=like.*${RUN}*`, { method: 'DELETE' })
  await admin(`/rest/v1/data_sources?name=like.*${RUN}*`, { method: 'DELETE' })
  for (const user of Object.values(users)) await admin(`/auth/v1/admin/users/${user.id}`, { method: 'DELETE' })
  console.log(`Limpieza: ${runs.length} cálculos, ${versions.length} versiones, ${paths.length + runPaths.length} archivos y ${owners.length} cuentas temporales eliminados.`)
}

const failed = results.filter(([ok]) => !ok)
console.log(`\n${results.length - failed.length}/${results.length} verificaciones superadas. Capturas en ${OUT}`)
process.exit(failed.length || !results.length ? 1 : 0)
