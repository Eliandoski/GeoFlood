// Textos y reglas compartidas por las pantallas.
export const CATEGORIES = {
  perimeter: { label: 'Perímetro urbano', type: 'vector', defaultName: 'Perímetro urbano de Esmeraldas', help: 'Polígonos. Define la cuadrícula común de 12,5 m.' },
  flood_inventory: { label: 'Inventario de inundaciones', type: 'vector', defaultName: 'Inventario histórico de inundaciones', help: 'Puntos o polígonos de eventos registrados.' },
  waterways: { label: 'Cauces', type: 'vector', defaultName: 'Cauces de Esmeraldas', help: 'Líneas o polígonos de ríos y drenajes.' },
  road_network: { label: 'Red vial', type: 'vector', defaultName: 'Red vial de Esmeraldas', help: 'Líneas de calles y carreteras.' },
  elevation: { label: 'Elevación (DEM)', type: 'raster', defaultName: 'Modelo digital de elevación', help: 'GeoTIFF, por ejemplo ALOS PALSAR.' },
  satellite: { label: 'Imagen satelital', type: 'raster', defaultName: 'Imagen satelital', help: 'GeoTIFF, por ejemplo Sentinel-1 o Sentinel-2.' },
  precipitation: { label: 'Precipitación', type: 'raster', defaultName: 'Precipitación', help: 'GeoTIFF de lluvia observada o acumulada.' },
  water_mask: { label: 'Máscara de agua', type: 'raster', defaultName: 'Agua Sentinel-2', help: 'Capa SCL de Sentinel-2 (agua = clase 6) o GeoTIFF binario (agua = 1). El modelo la usa para excluir el agua.' }
}

export const ACCEPT = { vector: '.geojson,.json,.gpkg,.zip', raster: '.tif,.tiff' }
export const FORMAT_HINT = { vector: 'GeoJSON, GeoPackage o Shapefile comprimido en ZIP (con .shx, .dbf y .prj).', raster: 'GeoTIFF georreferenciado (.tif o .tiff).' }
// Debe coincidir con MAX_UPLOAD_BYTES del backend: 25 MB en Render gratuito; 50 MB en Cloud Run.
export const MAX_UPLOAD_MB = Number(import.meta.env?.VITE_MAX_UPLOAD_MB) || 25

export const VERSION_STATUS = {
  awaiting_upload: { label: 'Pendiente de procesar', tone: 'bg-sand text-sand-ink' },
  queued: { label: 'En cola', tone: 'bg-sky text-sky-ink' },
  processing: { label: 'Procesando', tone: 'bg-sky text-sky-ink' },
  valid: { label: 'Válida', tone: 'bg-leaf text-leaf-ink' },
  invalid: { label: 'Rechazada', tone: 'bg-mark-50 text-mark-ink' },
  failed: { label: 'Falló el proceso', tone: 'bg-rose text-rose-ink' }
}

export const NORMALIZATION = {
  not_started: 'Sin iniciar',
  pending_grid: 'Esperando un perímetro válido',
  queued: 'En cola',
  processing: 'Procesando',
  done: 'Completada',
  failed: 'No se pudo completar'
}

export const ASSET_KIND = {
  original: 'Archivo original',
  processed_vector: 'Vector reproyectado (GeoPackage)',
  normalized_raster: 'Ráster alineado a 12,5 m',
  grid_mask: 'Máscara de la cuadrícula'
}

export const RESAMPLING = { bilinear: 'Bilineal', average: 'Promedio', nearest: 'Vecino más cercano', mode: 'Moda' }

export const isBusy = (v) => ['queued', 'processing'].includes(v?.status) || ['queued', 'processing'].includes(v?.normalization_status)

export const fmtDate = (value) => value ? new Date(value).toLocaleString('es-EC', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'
export const fmtDay = (value) => value ? new Date(`${value}T12:00:00`).toLocaleDateString('es-EC', { day: 'numeric', month: 'short', year: 'numeric' }) : '—'
export const fmtNumber = (value, digits = 2) => value == null || value === '' ? '—' : Number.isFinite(Number(value)) ? Number(value).toLocaleString('es-EC', { maximumFractionDigits: digits }) : String(value)
export const fmtBytes = (bytes) => bytes == null ? '—' : bytes < 1024 ? `${bytes} B` : bytes < 1048576 ? `${fmtNumber(bytes / 1024, 1)} KB` : `${fmtNumber(bytes / 1048576, 1)} MB`
