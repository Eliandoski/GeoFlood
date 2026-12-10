// Comprobaciones estáticas de la configuración que protege el visor.
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { ACCEPT, CATEGORIES, isBusy } from '../src/lib/labels.js'

const root = fileURLToPath(new URL('..', import.meta.url))
const sources = readdirSync(join(root, 'src'), { recursive: true })
  .filter((name) => /\.(jsx?|css)$/.test(name))
  .map((name) => [name, readFileSync(join(root, 'src', name), 'utf8')])

test('el navegador nunca usa la clave secreta', () => {
  for (const [name, text] of sources) assert.doesNotMatch(text, /sb_secret_|service_role|SUPABASE_SECRET/, name)
})

test('las categorías coinciden con las que admite la API', () => {
  const schema = readFileSync(join(root, '..', 'backend', 'app', 'schemas.py'), 'utf8')
  const accepted = [...schema.match(/Category = Literal\[([\s\S]*?)\]/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1])
  assert.deepEqual(Object.keys(CATEGORIES).sort(), accepted.sort())
  assert.equal(ACCEPT.raster, '.tif,.tiff')
})

test('Vercel exige HTTPS y una política de contenido restrictiva', () => {
  const config = JSON.parse(readFileSync(join(root, 'vercel.json'), 'utf8'))
  const headers = Object.fromEntries(config.headers[0].headers.map((h) => [h.key, h.value]))
  assert.match(headers['Content-Security-Policy'], /script-src 'self'/)
  // Sin comodines: el navegador solo puede enviar la sesión al proyecto y a la API propios.
  const destinations = headers['Content-Security-Policy'].match(/connect-src ([^;]+)/)[1].split(' ')
  assert.ok(destinations.includes('https://geoflood-api-cup5.onrender.com'))
  assert.ok(destinations.every((d) => !d.includes('*')), destinations.join(' '))
  assert.match(headers['Content-Security-Policy'], /frame-ancestors 'none'/)
  assert.match(headers['Strict-Transport-Security'], /max-age=\d+/)
})

test('se sondea mientras hay trabajo pendiente en el servidor', () => {
  assert.ok(isBusy({ status: 'queued' }))
  assert.ok(isBusy({ status: 'valid', normalization_status: 'processing' }))
  assert.ok(!isBusy({ status: 'valid', normalization_status: 'done' }))
})

test('las geometrías por páginas se reúnen completas y en orden', async () => {
  const { collectPages } = await import('../src/lib/geometry.js')
  const asked = []
  const pages = { '-1': { features: [1, 2], next: 1 }, 1: { features: [3], next: null } }
  const result = await collectPages(async (after) => { asked.push(after); return pages[after] })
  assert.deepEqual(result.features, [1, 2, 3])
  assert.deepEqual(asked, [-1, 1])
})

test('la leyenda y los códigos de variables coinciden con el servidor', async () => {
  const { VARIABLE_ORDER, legendTicks } = await import('../src/lib/variables.js')
  const server = ['variables', 'terrain', 'spectral'].map((name) => readFileSync(join(root, '..', 'backend', 'app', 'geo', `${name}.py`), 'utf8')).join('\n')
  for (const code of VARIABLE_ORDER) assert.ok(server.includes(`"${code}"`), code)
  assert.equal(legendTicks({ low: -0.5, high: 0.5, clipped_below: true })[0], `≤ ${(-0.5).toLocaleString('es-EC')}`)
  assert.deepEqual(legendTicks({ low: 0, high: 1200, clipped_above: true }), ['0', '600', '≥ 1.200'].map((t) => t.replace('1.200', (1200).toLocaleString('es-EC'))))
})

test('el filtro por clase oculta solo los colores apagados', async () => {
  const { hideClasses } = await import('../src/lib/classImage.js')
  const colors = ['#84b9f3', '#519ced', '#257de0', '#1b64be', '#0f4a96']
  // Cinco píxeles, uno por clase, y uno transparente fuera del área.
  const pixels = new Uint8ClampedArray([...colors.flatMap((c) => [...[1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)), 255]), 0, 0, 0, 0])
  hideClasses(pixels, colors, new Set([2, 5]))
  assert.deepEqual([...Array(6).keys()].map((i) => pixels[4 * i + 3]), [255, 0, 255, 255, 0, 0])
})

test('los colores de las clases coinciden con los del servidor', () => {
  const server = readFileSync(join(root, '..', 'backend', 'app', 'geo', 'variables.py'), 'utf8')
  assert.match(server, /CLASS_HEX = \["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"\]/)
})

test('los roles, las operaciones y la contraseña coinciden con el servidor', async () => {
  const { ACTIONS, MIN_PASSWORD, ROLES, randomPassword } = await import('../src/lib/admin.js')
  const schema = readFileSync(join(root, '..', 'backend', 'app', 'schemas.py'), 'utf8')
  const accepted = [...schema.match(/Role = Literal\[([^\]]*)\]/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1])
  assert.deepEqual(ROLES.map(([code]) => code), accepted)
  assert.ok(schema.includes(`MIN_PASSWORD = ${MIN_PASSWORD}`))
  const migrations = join(root, '..', 'supabase', 'migrations')
  const sql = readdirSync(migrations).map((name) => readFileSync(join(migrations, name), 'utf8')).join(' ')
  const audited = new Set([...sql.matchAll(/'((?:layer_version|job|variables|model|role|account|incident)\.[a-z_]+)'/g)].map((m) => m[1]))
  for (const action of audited) assert.ok(ACTIONS[action], `falta el texto de ${action}`)
  const first = randomPassword()
  assert.match(first, /^[a-km-zA-HJ-NP-Z2-9]{16}$/)
  assert.notEqual(first, randomPassword())
})

test('filtrar antes de que llegue la imagen del mapa no falla', async () => {
  const { visibleImage } = await import('../src/lib/classImage.js')
  // La imagen todavía se descarga: no hay dirección ni copia filtrada.
  for (const url of [undefined, null]) assert.equal(visibleImage(url, '13', null), url)
  assert.equal(visibleImage('blob:a', '', null), 'blob:a')
  assert.equal(visibleImage('blob:a', '1', null), 'blob:a')
  assert.equal(visibleImage('blob:a', '1', { url: 'blob:a', result: 'data:a' }), 'data:a')
  // La copia de otra imagen no se muestra.
  assert.equal(visibleImage('blob:b', '1', { url: 'blob:a', result: 'data:a' }), 'blob:b')
  assert.equal(visibleImage('blob:a', '', { url: 'blob:a', result: 'data:a' }), 'blob:a')
})

test('el nivel de un punto sale del píxel que lo contiene', async () => {
  const { pixelAt, classOfPixel } = await import('../src/lib/pointClass.js')
  const bounds = [-80, 0, -79, 1]
  assert.deepEqual(pixelAt({ longitude: -80, latitude: 1 }, bounds, 100, 50), [0, 0])
  assert.deepEqual(pixelAt({ longitude: -79.5, latitude: 0.5 }, bounds, 100, 50), [50, 25])
  for (const out of [{ longitude: -81, latitude: 0.5 }, { longitude: -79, latitude: 0.5 }, { longitude: -79.5, latitude: 0 }]) assert.equal(pixelAt(out, bounds, 100, 50), null)
  const colors = ['#84b9f3', '#519ced', '#257de0', '#1b64be', '#0f4a96']
  assert.equal(classOfPixel([0x84, 0xb9, 0xf3, 255], colors), 1)
  assert.equal(classOfPixel([0x0f, 0x4a, 0x96, 255], colors), 5)
  assert.equal(classOfPixel([0x0f, 0x4a, 0x96, 0], colors), null)
  assert.equal(classOfPixel([1, 2, 3, 255], colors), null)
})

test('cada pantalla del panel pertenece a uno de los seis módulos', async () => {
  const { MODULES, moduleOf } = await import('../src/lib/modules.js')
  assert.deepEqual(MODULES.map((m) => m.number), [1, 2, 3, 4, 5, 6])
  const expected = { '/tecnico': 1, '/tecnico/importar': 1, '/tecnico/capas/x': 1, '/tecnico/variables/x': 2, '/tecnico/modelos/x/reporte': 3, '/tecnico/mapas': 4, '/tecnico/publicacion': 5, '/tecnico/cuenta': 6, '/tecnico/cuentas': 6, '/tecnico/bitacora': 6 }
  for (const [path, number] of Object.entries(expected)) assert.equal(moduleOf(path), number, path)
})
