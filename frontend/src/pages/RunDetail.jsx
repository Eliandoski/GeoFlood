import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Download } from 'lucide-react'
import LayerMap from '../components/LayerMap'
import { Empty, FilterTabs, ListSkeleton, Notice, PageHeader, RefreshButton, TestBadge, useLoad, usePolling } from '../components/ui'
import { wakeApi } from '../lib/api'
import { fmtBytes, fmtDate, fmtNumber } from '../lib/labels'
import { RUN_STATUS, VARIABLE_ORDER, isRunning, legendTicks } from '../lib/variables'
import { supabase, unwrap } from '../lib/supabase'

async function fetchRun(id) {
  const run = await unwrap(supabase.from('analysis_runs')
    .select('*, run_inputs(role, layer_versions(id, version_number, layers(name))), run_variables(*)')
    .eq('id', id).maybeSingle(), 'No se pudo leer el cálculo.')
  if (!run) return { run: null }
  return { run, grid: await unwrap(supabase.rpc('reference_grid')) }
}

// La imagen se descarga con la sesión (el bucket es privado) y se muestra desde memoria.
function usePreview(variable) {
  const [state, setState] = useState({})
  const path = variable?.preview_path
  useEffect(() => {
    if (!path) return
    let alive = true
    let url
    supabase.storage.from(variable.bucket).download(path).then(({ data, error }) => {
      if (!alive) return
      if (error) { console.error(error); setState({ path, error: 'No se pudo cargar la imagen del mapa.' }); return }
      url = URL.createObjectURL(data)
      setState({ path, url })
    })
    return () => { alive = false; if (url) URL.revokeObjectURL(url) }
  }, [path]) // eslint-disable-line react-hooks/exhaustive-deps
  return state.path === path ? state : {}
}

function Legend({ variable }) {
  const { scale, unit, name } = variable
  return <figure className="card" aria-label={`Escala de ${name}`}>
    <figcaption className="mb-2 font-bold">{name} <span className="font-normal text-muted">({unit})</span></figcaption>
    <div className="h-4 rounded-full border border-line" style={{ background: `linear-gradient(90deg, ${scale.colors.join(', ')})` }} />
    <div className="num mt-1 flex justify-between text-[13px]">{legendTicks(scale).map((tick, i) => <span key={i}>{tick}</span>)}</div>
    <p className="mt-2 text-sm text-muted">Más oscuro = valor mayor.{scale.clipped_above && ' Los valores por encima del percentil 98 comparten el tono más oscuro.'}{scale.clipped_below && ' Los inferiores al percentil 2, el más claro.'}</p>
  </figure>
}

export default function RunDetail() {
  const { id } = useParams()
  const { data, error, loading, load } = useLoad(() => fetchRun(id), [id])
  const [code, setCode] = useState('')
  const [opacity, setOpacity] = useState(0.75)
  const [failure, setFailure] = useState('')
  const run = data?.run
  usePolling(isRunning(run), () => load(true), 3000)
  usePolling(isRunning(run), wakeApi, 60000)

  const variables = useMemo(() => [...(run?.run_variables || [])].sort((a, b) => VARIABLE_ORDER.indexOf(a.code) - VARIABLE_ORDER.indexOf(b.code)), [run])
  const variable = variables.find((v) => v.code === code) || variables[0]
  const preview = usePreview(variable)

  if (loading && !data) return <><PageHeader title="Cálculo" back="/tecnico/variables" /><ListSkeleton /></>
  if (error && !run) return <><PageHeader title="Cálculo" back="/tecnico/variables" /><Notice kind="error">{error}</Notice></>
  if (!run) return <><PageHeader title="Cálculo" back="/tecnico/variables" /><Empty title="No se encontró este cálculo" /></>

  const stale = data.grid && run.grid_id !== data.grid.id
  const layers = []
  if (variable && preview.url) layers.push({ id: `img-${variable.id}`, image: preview.url, bounds: variable.preview_bounds, opacity })
  if (!stale && data.grid?.perimeter) layers.push({ id: `ref-${data.grid.id}`, name: 'Perímetro', category: 'outline', isTest: data.grid.is_test_material, data: { type: 'Feature', properties: {}, geometry: data.grid.perimeter } })

  const download = async (item) => {
    setFailure('')
    const { data: signed, error: problem } = await supabase.storage.from(item.bucket).createSignedUrl(item.object_path, 60, { download: true })
    if (problem) { console.error(problem); setFailure('No se pudo preparar la descarga.'); return }
    window.location.assign(signed.signedUrl)
  }

  return <div className="space-y-4">
    <PageHeader title="Variables calculadas" subtitle={fmtDate(run.created_at)} back="/tecnico/variables" actions={<RefreshButton onClick={() => load()} loading={loading} />} />
    <p className="-mt-3 flex flex-wrap gap-2" aria-live="polite"><span className={`badge ${RUN_STATUS[run.status].tone}`} data-run-status={run.status}>{isRunning(run) && <span className="spinner" aria-hidden="true" />}{RUN_STATUS[run.status].label}</span>{run.is_test_material && <TestBadge />}</p>
    {isRunning(run) && <Notice kind="info">El servidor está calculando. Esta pantalla se actualiza sola.</Notice>}
    {run.status === 'failed' && <Notice kind="error" title="El cálculo no se completó">{run.error_message}</Notice>}
    {stale && <Notice kind="warn" title="Calculado sobre una cuadrícula anterior">Hay un perímetro de referencia distinto: repite el cálculo.</Notice>}
    {run.warnings.length > 0 && <Notice kind="warn" title="Observaciones"><ul className="list-disc pl-5">{run.warnings.map((w, i) => <li key={i}>{w.message}</li>)}</ul></Notice>}
    {failure && <Notice kind="error">{failure}</Notice>}

    {variable && <>
      <FilterTabs label="Variable en el mapa" value={variable.code} onChange={setCode} tabs={variables.map((v) => ({ id: v.code, label: v.name }))} />
      {preview.error && <Notice kind="error">{preview.error}</Notice>}
      <LayerMap layers={layers} label={`Mapa de ${variable.name}`} />
      <div className="card flex flex-wrap items-center gap-3">
        <label htmlFor="opacidad" className="font-semibold">Opacidad</label>
        <input id="opacidad" type="range" min="0.2" max="1" step="0.05" className="min-w-0 flex-1" value={opacity} onChange={(e) => setOpacity(Number(e.target.value))} />
        <span className="num text-sm text-muted">{Math.round(opacity * 100)} %</span>
      </div>
      <Legend variable={variable} />

      <section className="card min-w-0">
        <div className="table-wrapper" role="region" aria-labelledby="tabla-variables" tabIndex={0}>
          <table className="data-table">
            <caption id="tabla-variables">Estadísticas dentro del perímetro</caption>
            <thead><tr><th scope="col">Variable</th><th scope="col">Mínimo</th><th scope="col">Mediana</th><th scope="col">Media</th><th scope="col">Percentil 98</th><th scope="col">Máximo</th></tr></thead>
            <tbody>{variables.map((v) => <tr key={v.id}>
              <th scope="row">{v.name} <span className="font-normal text-muted">({v.unit})</span></th>
              {[['Mínimo', 'min'], ['Mediana', 'median'], ['Media', 'mean'], ['Percentil 98', 'p98'], ['Máximo', 'max']].map(([label, key]) => <td key={key} className="num" data-label={label}>{fmtNumber(v.stats[key], 2)}</td>)}
            </tr>)}</tbody>
          </table>
        </div>
      </section>

      <section className="card min-w-0">
        <h2 className="mb-1 text-lg font-bold">Archivos GeoTIFF</h2>
        <p className="mb-3 text-sm text-muted">Float32, NoData −9999 fuera del perímetro, alineados a la cuadrícula.</p>
        <ul className="divide-y divide-line">
          {variables.map((v) => <li key={v.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">
            <div className="min-w-0 flex-1 basis-56">
              <p className="font-semibold">{v.name} <span className="num font-normal text-muted">{fmtBytes(v.size_bytes)}</span></p>
              <p className="num break-all text-[13px] text-muted">SHA-256 {v.sha256}</p>
            </div>
            <button type="button" className="btn-secondary" onClick={() => download(v)}><Download size={18} aria-hidden="true" />Descargar<span className="sr-only"> {v.name}</span></button>
          </li>)}
        </ul>
      </section>
    </>}

    <section className="card min-w-0">
      <h2 className="mb-3 text-lg font-bold">Trazabilidad</h2>
      <ul className="space-y-1">
        {run.run_inputs.map((i) => <li key={i.role} className="break-words">Entrada: <Link className="font-semibold text-plano underline" to={`/tecnico/capas/${i.layer_versions.id}`}>{i.layer_versions.layers.name} v{i.layer_versions.version_number}</Link></li>)}
        {run.processing_info?.grid && <li>Cuadrícula: <span className="num">{run.processing_info.grid.width} × {run.processing_info.grid.height}</span> celdas, {fmtNumber(run.processing_info.grid.cells_inside, 0)} dentro del perímetro</li>}
        {run.processing_info?.seconds != null && <li>Tiempo de cálculo: {fmtNumber(run.processing_info.seconds, 1)} s</li>}
        {run.run_inputs.some((i) => ['waterways', 'road_network'].includes(i.role)) && <li>Distancia: euclidiana desde el centro de cada celda. Densidad: longitud de líneas en un círculo de {fmtNumber(run.parameters.density_radius_m, 0)} m de radio.</li>}
        {run.run_inputs.some((i) => i.role === 'elevation') && <li>Terreno: analizado a {fmtNumber(run.parameters.hydrology_resolution_m, 1)} m, con relleno de depresiones y flujo múltiple; resultado llevado a la cuadrícula de 12,5 m.</li>}
        {run.run_inputs.some((i) => i.role === 'satellite') && <li>NDVI = (B08 − B04) / (B08 + B04). NDBI = (B11 − B08) / (B11 + B08).</li>}
      </ul>
    </section>
  </div>
}
