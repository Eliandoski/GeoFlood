import { useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Check, Download, Globe, GlobeLock, Play, RefreshCw } from 'lucide-react'
import LayerMap, { extentToGeoJson } from '../components/LayerMap'
import { Empty, ListSkeleton, Notice, PageHeader, PublishedBadge, RefreshButton, StatusBadge, TestBadge, useLoad, usePolling } from '../components/ui'
import { normalizeVersion, processImport, setPublished, wakeApi } from '../lib/api'
import { ASSET_KIND, CATEGORIES, NORMALIZATION, RESAMPLING, fmtBytes, fmtDate, fmtDay, fmtNumber, isBusy } from '../lib/labels'
import { fetchGeometry, supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const STALE_MS = 15 * 60 * 1000
const JOB_KIND = { ingest: 'Importación', normalize: 'Normalización' }
const JOB_STATUS = { queued: 'En cola', running: 'En ejecución', succeeded: 'Terminado', failed: 'No completado' }

async function fetchVersion(id) {
  const version = await unwrap(supabase.from('layer_versions')
    .select('*, layers(name, category), data_sources(name, organization), layer_assets!layer_assets_layer_version_id_fkey(*), import_jobs(*)')
    .eq('id', id).maybeSingle())
  if (!version) return { version: null }
  return { version, grid: await unwrap(supabase.rpc('reference_grid')) }
}

// La geometría se pide aparte: una capa densa no retrasa el estado ni los metadatos.
function useGeometry(version) {
  const id = version?.status === 'valid' && version.data_type === 'vector' ? version.id : null
  const [state, setState] = useState({})
  useEffect(() => {
    if (!id) return
    let alive = true
    setState({})
    fetchGeometry('layer_version_geojson', id)
      .then((data) => alive && setState({ id, data }))
      .catch((e) => alive && setState({ id, error: e.message }))
    return () => { alive = false }
  }, [id])
  return { data: state.id === id ? state.data : null, error: state.id === id ? state.error : '', loading: Boolean(id) && state.id !== id }
}

function Steps({ version }) {
  const raster = version.data_type === 'raster'
  const failed = ['invalid', 'failed'].includes(version.status) || version.normalization_status === 'failed'
  const done = version.status === 'valid' && (!raster || version.normalization_status === 'done')
  const current = done ? 3 : version.status === 'valid' ? 2 : version.status === 'awaiting_upload' ? 0 : 1
  const names = ['Carga', 'Validación', raster ? 'Normalización a 12,5 m' : 'Reproyección', 'Lista']
  return <ol className="card grid gap-2 sm:grid-cols-4" aria-label="Avance de la importación">
    {names.map((name, i) => {
      const complete = done || i < current
      return <li key={name} aria-current={!done && i === current ? 'step' : undefined} className="flex items-center gap-2.5">
        <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full border-2 text-[13px] font-bold ${complete ? 'border-plano bg-plano text-white' : i === current ? (failed ? 'border-mark bg-mark text-white' : 'border-plano bg-white text-plano') : 'border-line text-muted'}`}>{complete ? <Check size={15} aria-hidden="true" /> : i + 1}</span>
        <span className={complete || i === current ? 'font-semibold' : 'text-muted'}>{name}{complete && <span className="sr-only"> (completado)</span>}</span>
      </li>
    })}
  </ol>
}

function Data({ title, items }) {
  const known = items.filter(([, value]) => value != null && value !== false && value !== '')
  if (!known.length) return null
  return <section className="card min-w-0">
    <h2 className="mb-3 text-lg font-bold">{title}</h2>
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {known.map(([label, value]) => <div key={label} className="min-w-0">
        <dt className="text-sm text-muted">{label}</dt>
        <dd className="break-words font-semibold">{value}</dd>
      </div>)}
    </dl>
  </section>
}

function RasterDetails({ version }) {
  const m = version.raster_metadata
  const p = version.processing_info?.normalization
  if (!m) return null
  return <>
    <Data title="Ráster original" items={[
      ['Resolución original', `${m.resolution.map((v) => fmtNumber(v, 8)).join(' × ')} ${m.resolution_units} (≈ ${fmtNumber(m.approx_resolution_m, 2)} m)`],
      ['Tamaño', `${fmtNumber(m.width, 0)} × ${fmtNumber(m.height, 0)} píxeles · ${m.bands} banda(s)`],
      ['Tipo de dato', [...new Set(m.dtype)].join(', ')],
      ['NoData declarado', m.nodata.map((v) => v ?? 'ninguno').join(', ')],
      ['Extensión original', <span className="num">{m.bounds_original.map((v) => fmtNumber(v, 6)).join(' · ')}</span>]
    ]} />
    <section className="card min-w-0">
      <div className="table-wrapper" role="region" aria-labelledby="tabla-bandas" tabIndex={0}>
        <table className="data-table">
          <caption id="tabla-bandas">Estadísticas por banda del original</caption>
          <thead><tr><th scope="col">Banda</th><th scope="col">Píxeles con dato</th><th scope="col">Píxeles NoData</th><th scope="col">Mínimo</th><th scope="col">Máximo</th></tr></thead>
          <tbody>{m.band_statistics.map((b) => <tr key={b.band}>
            <th scope="row">Banda {b.band}</th>
            <td className="num" data-label="Píxeles con dato">{fmtNumber(b.valid_pixels, 0)} ({fmtNumber(b.valid_pct, 2)} %)</td>
            <td className="num" data-label="Píxeles NoData">{fmtNumber(b.nodata_pixels, 0)}</td>
            <td className="num" data-label="Mínimo">{fmtNumber(b.min, 4)}</td>
            <td className="num" data-label="Máximo">{fmtNumber(b.max, 4)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>
    {p && <Data title="Normalización a la cuadrícula común" items={[
      ['Remuestreo de valores', RESAMPLING[p.resampling] || p.resampling],
      ['Motivo', p.resampling_reason],
      ['Remuestreo de la máscara de datos', RESAMPLING[p.validity_resampling]],
      ['Resolución de salida', `${fmtNumber(p.target_resolution_m, 1)} m`],
      ['NoData de salida', `${p.output_nodata} (${p.output_dtype})`],
      ['Cobertura del perímetro con datos', version.perimeter_coverage_pct != null ? `${fmtNumber(version.perimeter_coverage_pct)} %` : null],
      ['Regla de NoData', p.nodata_rule]
    ]} />}
  </>
}

export default function VersionDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const { data, error, loading, load } = useLoad(() => fetchVersion(id), [id])
  const [acting, setActing] = useState('')
  const [actionError, setActionError] = useState('')
  const version = data?.version
  const geometry = useGeometry(version)
  usePolling(isBusy(version), () => load(true), 3000)
  usePolling(isBusy(version), wakeApi, 60000)

  const mapLayers = useMemo(() => {
    if (!version || version.status !== 'valid') return []
    const category = version.layers.category
    const layers = []
    // El perímetro de referencia da contexto a las demás capas.
    if (category !== 'perimeter' && data.grid?.perimeter) layers.push({ id: `ref-${data.grid.id}`, name: 'Perímetro de referencia', category: 'perimeter', isTest: data.grid.is_test_material, data: { type: 'Feature', properties: {}, geometry: data.grid.perimeter } })
    if (geometry.data) layers.push({ id: version.id, name: version.layers.name, category, isTest: version.is_test_material, data: geometry.data })
    else if (version.data_type === 'raster' && version.extent_wgs84) layers.push({ id: `ext-${version.id}`, name: 'Extensión del ráster', category: 'footprint', data: extentToGeoJson(version.extent_wgs84) })
    return layers
  }, [version?.id, version?.status, geometry.data, data?.grid?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  if (loading && !data) return <><PageHeader title="Capa" back="/tecnico" /><ListSkeleton /></>
  if (error && !version) return <><PageHeader title="Capa" back="/tecnico" /><Notice kind="error">{error}</Notice></>
  if (!version) return <><PageHeader title="Capa" back="/tecnico" /><Empty title="No se encontró esta versión">Puede que no exista o que tu cuenta no tenga permiso para verla.</Empty></>

  const act = async (name, operation) => {
    setActing(name); setActionError('')
    try { await operation(); await load(true) } catch (e) { setActionError(e.message) } finally { setActing('') }
  }
  const jobs = [...version.import_jobs].sort((a, b) => b.created_at.localeCompare(a.created_at))
  const assets = [...version.layer_assets].sort((a, b) => (a.kind === 'original' ? -1 : b.kind === 'original' ? 1 : b.created_at.localeCompare(a.created_at)))
  const stalled = isBusy(version) && jobs[0] && Date.now() - new Date(jobs[0].started_at || jobs[0].created_at).getTime() > STALE_MS
  const staleGrid = version.data_type === 'raster' && version.normalization_status === 'done' && data.grid && version.grid_id !== data.grid.id
  const canProcess = can('layers.process')
  const showProcess = canProcess && (['awaiting_upload', 'failed'].includes(version.status) || (stalled && version.status !== 'valid'))
  const showNormalize = canProcess && version.status === 'valid' && version.data_type === 'raster' && (['pending_grid', 'failed'].includes(version.normalization_status) || staleGrid || stalled)
  const showPublish = can('layers.publish') && version.status === 'valid' && version.data_type === 'vector' && !version.is_test_material

  const download = async (asset) => {
    setActionError('')
    const { data: signed, error: failure } = await supabase.storage.from(asset.bucket).createSignedUrl(asset.object_path, 60, { download: true })
    if (failure) { console.error(failure); setActionError('No se pudo preparar la descarga.'); return }
    window.location.assign(signed.signedUrl)
  }

  return <div className="space-y-4">
    <PageHeader title={version.layers.name} subtitle={`${CATEGORIES[version.layers.category]?.label} · versión ${version.version_number}`} back="/tecnico" actions={<RefreshButton onClick={() => load()} loading={loading} />} />

    <p className="-mt-3 flex flex-wrap items-center gap-2" aria-live="polite"><StatusBadge status={version.status} />{version.published_at && <PublishedBadge />}{version.is_test_material && <TestBadge />}</p>
    <Steps version={version} />

    {error && <Notice kind="error">{error}</Notice>}
    {isBusy(version) && !stalled && <Notice kind="info">El servidor está procesando el archivo. Esta pantalla se actualiza sola.</Notice>}
    {stalled && <Notice kind="warn" title="El trabajo está tardando demasiado">Puedes volver a solicitarlo.</Notice>}
    {version.status === 'invalid' && <Notice kind="error" title="El archivo fue rechazado">
      <ul className="list-disc pl-5">{version.validation_errors.map((e, i) => <li key={i}>{e.message}</li>)}</ul>
      <p className="mt-2">Corrige el archivo y cárgalo como una versión nueva.</p>
    </Notice>}
    {version.status === 'failed' && <Notice kind="error" title="El proceso no se completó">{version.validation_errors[0]?.message || jobs[0]?.error_message}</Notice>}
    {version.status === 'awaiting_upload' && <Notice kind="warn" title="Falta solicitar el procesamiento">La importación quedó registrada. Si el archivo terminó de subir, procésalo; si no, vuelve a importarlo.</Notice>}
    {version.normalization_status === 'failed' && <Notice kind="error" title="No se pudo normalizar">{version.normalization_error}</Notice>}
    {staleGrid && <Notice kind="warn" title="Alineada a una cuadrícula anterior">Hay un perímetro de referencia distinto. Vuelve a normalizar esta capa.</Notice>}
    {version.validation_warnings?.length > 0 && <Notice kind="warn" title="Observaciones"><ul className="list-disc pl-5">{version.validation_warnings.map((w, i) => <li key={i}>{w.message}</li>)}</ul></Notice>}
    {actionError && <Notice kind="error">{actionError}</Notice>}

    {(showProcess || showNormalize || showPublish) && <div className="flex flex-wrap gap-2">
      {showProcess && <button type="button" className="btn-primary" disabled={Boolean(acting)} onClick={() => act('process', () => processImport(version.id, version.upload_path))}><Play size={18} aria-hidden="true" />{version.status === 'failed' ? 'Reintentar' : 'Procesar'}</button>}
      {showNormalize && <button type="button" className="btn-primary" disabled={Boolean(acting)} onClick={() => act('normalize', () => normalizeVersion(version.id))}><RefreshCw size={18} aria-hidden="true" />Normalizar</button>}
      {showPublish && (version.published_at
        ? <button type="button" className="btn-danger" disabled={Boolean(acting)} onClick={() => act('publish', () => setPublished(version.id, false))}><GlobeLock size={18} aria-hidden="true" />Retirar del visor</button>
        : <button type="button" className="btn-primary" disabled={Boolean(acting) || version.license_terms.length < 3} onClick={() => act('publish', () => setPublished(version.id, true))}><Globe size={18} aria-hidden="true" />Publicar en el visor</button>)}
      {acting && <span className="inline-flex items-center gap-2 text-muted" role="status"><span className="spinner" aria-hidden="true" />Enviando…</span>}
    </div>}
    {showPublish && !version.published_at && version.license_terms.length < 3 && <p className="text-sm text-muted">Para publicar se requieren las condiciones de uso: carga una versión nueva que las incluya.</p>}
    {version.is_test_material && version.status === 'valid' && <p className="text-sm text-muted">El material de prueba solo se ve en este panel; no puede publicarse.</p>}

    {geometry.loading && <Notice kind="info">Cargando la geometría de la capa…</Notice>}
    {geometry.error && <Notice kind="error">{geometry.error}</Notice>}
    {mapLayers.length > 0 && <section aria-label="Mapa de la capa"><LayerMap layers={mapLayers} label={`Mapa de ${version.layers.name}`} />
      {version.data_type === 'raster' && <p className="mt-2 text-sm text-muted">El recuadro punteado marca la extensión del ráster; los valores se consultan descargando el archivo.</p>}
    </section>}

    <Data title="Fuente y versión" items={[
      ['Fuente', version.data_sources.name],
      ['Institución', version.data_sources.organization],
      ['Fecha de la fuente', fmtDay(version.source_date)],
      ['Versión', version.version_number],
      ['Registrada', fmtDate(version.created_at)],
      ['Publicada', version.published_at ? fmtDate(version.published_at) : 'No'],
      ['Archivo', version.original_filename],
      ['Enlace', version.source_url],
      ['Condiciones de uso', version.license_terms || 'Sin registrar'],
      ['Notas', version.notes]
    ]} />

    <Data title="Metadatos geográficos" items={[
      ['CRS original', version.crs_original],
      ['CRS procesado', version.crs_processed],
      ['Extensión (O · S · E · N, WGS 84)', version.extent_wgs84 && <span className="num">{version.extent_wgs84.map((v) => v.toFixed(6)).join(' · ')}</span>],
      ['Entidades', version.feature_count != null ? fmtNumber(version.feature_count, 0) : null],
      ['Geometrías', version.geometry_types?.join(', ')],
      ['Superficie', version.processing_info?.area_km2 != null ? `${fmtNumber(version.processing_info.area_km2, 3)} km²` : null],
      ['Celdas de la cuadrícula', version.processing_info?.grid ? `${fmtNumber(version.processing_info.grid.cells_inside, 0)} dentro del perímetro (${version.processing_info.grid.width} × ${version.processing_info.grid.height})` : null],
      ['Entidades que tocan el perímetro', version.processing_info?.reference_perimeter ? fmtNumber(version.processing_info.reference_perimeter.features_intersecting, 0) : null],
      ['Normalización', version.status === 'valid' ? NORMALIZATION[version.normalization_status] : null]
    ]} />

    <RasterDetails version={version} />

    {assets.length > 0 && <section className="card min-w-0">
      <h2 className="mb-1 text-lg font-bold">Archivos en Storage</h2>
      <p className="mb-3 text-sm text-muted">Cada derivado conserva el vínculo con su original.</p>
      <ul className="divide-y divide-line">
        {assets.map((a) => <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">
          <div className="min-w-0 flex-1 basis-56">
            <p className="font-semibold">{ASSET_KIND[a.kind]} <span className="num font-normal text-muted">{fmtBytes(a.size_bytes)}</span></p>
            <p className="num break-all text-[13px] text-muted">{a.object_path.split('/').pop()} · {fmtDate(a.created_at)}</p>
            <p className="num break-all text-[13px] text-muted">SHA-256 {a.sha256}</p>
          </div>
          <button type="button" className="btn-secondary" onClick={() => download(a)}><Download size={18} aria-hidden="true" />Descargar<span className="sr-only"> {ASSET_KIND[a.kind]}</span></button>
        </li>)}
      </ul>
    </section>}

    {jobs.length > 0 && <section className="card min-w-0">
      <h2 className="mb-3 text-lg font-bold">Trabajos de procesamiento</h2>
      <ul className="space-y-2">
        {jobs.map((j) => <li key={j.id} className="rounded-xl border border-line p-3">
          <p className="font-semibold">{JOB_KIND[j.kind]} · {JOB_STATUS[j.status]}</p>
          <p className="num text-[13px] text-muted">{fmtDate(j.created_at)}{j.finished_at ? ` → ${fmtDate(j.finished_at)}` : ''}</p>
          {j.error_message && <p className="mt-1 break-words text-sm text-mark-ink">{j.error_message}</p>}
        </li>)}
      </ul>
    </section>}
  </div>
}
