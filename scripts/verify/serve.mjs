// Sirve `frontend/dist` aplicando las cabeceras de vercel.json (incluida la política de contenido).
//   API_URL=http://127.0.0.1:8000 node serve.mjs
import { createReadStream, existsSync, readFileSync, statSync } from 'node:fs'
import { createServer } from 'node:http'
import { extname, join, normalize, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const frontend = fileURLToPath(new URL('../../frontend', import.meta.url))
const dist = join(frontend, 'dist')
const port = Number(process.env.PORT || 4173)
const types = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png' }

const config = JSON.parse(readFileSync(join(frontend, 'vercel.json'), 'utf8'))
const headers = Object.fromEntries(config.headers[0].headers.map((h) => [h.key, h.value]))
// Solo en local: se autoriza la API sin HTTPS y no se fuerza la actualización a HTTPS.
const api = process.env.API_URL ? new URL(process.env.API_URL).origin : ''
headers['Content-Security-Policy'] = headers['Content-Security-Policy']
  .replace('connect-src', `connect-src ${api}`)
  .replace('; upgrade-insecure-requests', '')
delete headers['Strict-Transport-Security']

createServer((request, response) => {
  const path = decodeURIComponent(new URL(request.url, 'http://x').pathname)
  let file = normalize(join(dist, path))
  if (!file.startsWith(dist + sep) || !existsSync(file) || !statSync(file).isFile()) file = join(dist, 'index.html')
  response.writeHead(200, { ...headers, 'Content-Type': types[extname(file)] || 'application/octet-stream' })
  createReadStream(file).pipe(response)
}).listen(port, () => console.log(`Visor en http://localhost:${port}`))
