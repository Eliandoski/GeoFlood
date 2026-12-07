import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Download, FileText } from 'lucide-react'
import { ClassFilter, useClassFilter } from '../components/ClassFilter'
import { ClassLegend, Importance, PointExplanation } from '../components/Explanation'
import LayerMap from '../components/LayerMap'
import { Legend, OpacityControl, downloadObject, usePreview } from '../components/preview'
import { Empty, FilterTabs, ListSkeleton, Notice, PageHeader, RefreshButton, TestBadge, useLoad, usePolling } from '../components/ui'
import { classesGeoJson, explainCell, wakeApi } from '../lib/api'
import { fmtBytes, fmtDate, fmtNumber } from '../lib/labels'
import { INPUT_ROLE, MODEL_PARAMETERS, MODEL_STATUS, verdict } from '../lib/models'
import { VARIABLE_ORDER, isRunning } from '../lib/variables'
import { supabase, unwrap } from '../lib/supabase'
import { saveFile } from '../lib/download'
import PublishPanel from '../components/PublishPanel'

async function fetchModel(id) {
  const model = await unwrap(supabase.from('models')
    .select('*, model_inputs(role, layer_versions(id, version_number, layers(name))), model_variables(*), model_assets(*), maps(*), model_shap(*)')
    .eq('id', id).maybeSingle(), 'No se pudo leer el modelo.')
  if (!model) return { model: null }
  return { model, grid: await unwrap(supabase.rpc('reference_grid')) }
}

const metric = (value) => fmtNumber(value, 3)
const ASSET = { dataset: 'Conjunto de entrenamiento (CSV)', model: 'Modelo LightGBM (JSON)', contributions: 'Contribuciones SHAP por celda (GeoTIFF)' }
const MAP_NAME = { probability: 'Mapa de probabilidad (GeoTIFF)', classes: 'Mapa de cinco clases (GeoTIFF)' }

function Figure({ label, value, children }) {
  return <div className="card">
    <p className="text-sm font-semibold text-muted">{label}</p>
    <p className="num text-[34px] font-extrabold leading-tight">{value}</p>
    <p className="text-sm text-muted">{children}</p>
  </div>
}

export default function ModelDetail() {
  const { id } = useParams()
  const { data, error, loading, load } = useLoad(() => fetchModel(id), [id])
  const [opacity, setOpacity] = useState(0.75)
  const [failure, setFailure] = useState('')
  const [view, setView] = useState('classes')
  const [point, setPoint] = useState(null)
  const [explained, setExplained] = useState({})
  const asked = useRef(0)
  const model = data?.model
  usePolling(isRunning(model), () => load(true), 3000)
  usePolling(isRunning(model), wakeApi, 60000)
  const classified = model?.maps?.find((m) => m.kind === 'classes')
  const map = (view === 'classes' && classified) || model?.maps?.find((m) => m.kind === 'probability')
  const preview = usePreview(map)
  const filter = useClassFilter(map?.kind === 'classes' ? preview.url : null, map?.scale?.colors)
  const [exporting, setExporting] = useState(false)

  const exportGeoJson = async () => {
    setExporting(true); setFailure('')
    try {
      const data = await classesGeoJson(id)
      saveFile(`geoflood_modelo_${data.metadata.modelo_numero}_clases.geojson`, JSON.stringify(data), 'application/geo+json')
    } catch (e) { setFailure(e.message) }
    setExporting(false)
  }

  // Solo se muestra la respuesta del último punto pedido.
  const ask = async (next) => {
    const turn = ++asked.current
    setPoint(next)
    setExplained({ loading: true })
    try {
      const answer = await explainCell(id, next)
      if (turn === asked.current) setExplained({ answer })
    } catch (e) {
      if (turn === asked.current) setExplained({ error: e.message })
    }
  }

  const back = '/tecnico/modelos'
  if (loading && !data) return <><PageHeader title="Modelo" back={back} /><ListSkeleton /></>
  if (error && !model) return <><PageHeader title="Modelo" back={back} /><Notice kind="error">{error}</Notice></>
  if (!model) return <><PageHeader title="Modelo" back={back} /><Empty title="No se encontró este modelo" /></>

  const summary = model.summary || {}
  const done = model.status === 'succeeded'
  const result = verdict(model)
  const stale = data.grid && model.grid_id !== data.grid.id
  const variables = [...(model.model_variables || [])].sort((a, b) => VARIABLE_ORDER.indexOf(a.code) - VARIABLE_ORDER.indexOf(b.code))
  const layers = []
  // Identificador estable: cambiar entre mapas no vuelve a encuadrar la vista.
  const image = map?.kind === 'classes' ? filter.image : preview.url
  if (map && image) layers.push({ id: `img-${model.id}`, image, bounds: map.preview_bounds, opacity })
  if (!stale && data.grid?.perimeter) layers.push({ id: `ref-${data.grid.id}`, name: 'Perímetro', category: 'outline', isTest: data.grid.is_test_material, data: { type: 'Feature', properties: {}, geometry: data.grid.perimeter } })
  const download = async (item) => setFailure(await downloadObject(item))
  const files = [
    ...(model.maps || []).map((m) => ({ ...m, label: MAP_NAME[m.kind] })),
    ...(model.model_assets || []).map((a) => ({ ...a, label: ASSET[a.kind] }))
  ]

  return <div className="space-y-4">
    <PageHeader title={`Modelo ${model.number} de susceptibilidad`} subtitle={fmtDate(model.created_at)} back={back} actions={<RefreshButton onClick={() => load()} loading={loading} />} />
    <p className="-mt-3 flex flex-wrap gap-2" aria-live="polite">
      <span className={`badge ${MODEL_STATUS[model.status].tone}`} data-model-status={model.status}>{isRunning(model) && <span className="spinner" aria-hidden="true" />}{MODEL_STATUS[model.status].label}</span>
      {result && <span className={`badge ${result.tone}`}>{result.label}</span>}
      {model.is_test_material && <TestBadge />}
    </p>
    {isRunning(model) && <Notice kind="info">El servidor está entrenando y evaluando. Esta pantalla se actualiza sola.</Notice>}
    {model.status === 'failed' && <Notice kind="error" title="El entrenamiento no se completó">{model.error_message}</Notice>}
    {done && !summary.target?.met && <Notice kind="error" title="Modelo no aceptado">No alcanza AUC-ROC ≥ {fmtNumber(summary.target?.min_auc, 2)} y Brier ≤ {fmtNumber(summary.target?.max_brier, 2)} en bloques independientes. El mapa solo sirve para revisión técnica: no debe publicarse ni usarse para decidir.</Notice>}
    {stale && <Notice kind="warn" title="Entrenado sobre una cuadrícula anterior">Hay un perímetro de referencia distinto.</Notice>}
    {model.warnings.filter((w) => w.code !== 'target_not_met').length > 0 && <Notice kind="warn" title="Observaciones"><ul className="list-disc pl-5">{model.warnings.filter((w) => w.code !== 'target_not_met').map((w, i) => <li key={i}>{w.message}</li>)}</ul></Notice>}
    {failure && <Notice kind="error">{failure}</Notice>}

    {done && <>
      <div className="grid gap-3 sm:grid-cols-2">
        <Figure label="AUC-ROC (0,5 = azar; 1 = perfecto)" value={metric(summary.auc.mean)}>Entre {metric(summary.auc.min)} y {metric(summary.auc.max)} según el sorteo.</Figure>
        <Figure label="Brier (0 = perfecto)" value={metric(summary.brier.mean)}>Entre {metric(summary.brier.min)} y {metric(summary.brier.max)}. Sin información se obtiene {metric(summary.brier_baseline)}.</Figure>
      </div>
      {summary.population_brier && <p className="text-sm text-slate-600">
        Métrica adicional, que no decide la aceptación: a la prevalencia de las celdas con registro ({(summary.population_brier.prevalence * 100).toLocaleString("es-EC", { maximumFractionDigits: 3 })} %) el Brier es {fmtNumber(summary.population_brier.brier.mean, 5)} y el de quien no sabe nada, {fmtNumber(summary.population_brier.reference, 5)}. Con una prevalencia tan baja el Brier es pequeño aunque el modelo no discrimine; la habilidad ({fmtNumber(summary.population_brier.skill.mean, 3)}; 0 = sin información, 1 = perfecto) es la cifra comparable.{summary.profile && ` Perfil de entrenamiento: ${summary.profile === "regularized" ? "regularizado" : "estándar"}.`}
      </p>}

      <section className="card min-w-0">
        <div className="table-wrapper" role="region" aria-labelledby="tabla-particiones" tabIndex={0}>
          <table className="data-table">
            <caption id="tabla-particiones">Resultados por partición espacial (media de los sorteos)</caption>
            <thead><tr><th scope="col">Partición</th><th scope="col">Bloques</th><th scope="col">Inundadas evaluadas</th><th scope="col">AUC-ROC</th><th scope="col">Rango del AUC</th><th scope="col">Brier</th></tr></thead>
            <tbody>{summary.folds.map((f) => <tr key={f.fold}>
              <th scope="row">{f.fold + 1}</th>
              <td className="num" data-label="Bloques">{f.blocks}</td>
              <td className="num" data-label="Inundadas evaluadas">{f.positives}</td>
              <td className="num" data-label="AUC-ROC">{metric(f.auc.mean)}</td>
              <td className="num" data-label="Rango del AUC">{metric(f.auc.min)} a {metric(f.auc.max)}</td>
              <td className="num" data-label="Brier">{metric(f.brier.mean)}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>

      <h2 className="text-lg font-bold">Mapa de susceptibilidad relativa</h2>
      {!classified && <Notice kind="info" title="Sin clases ni explicación">Este modelo se entrenó antes del módulo 4. Entrena uno nuevo para obtenerlas.</Notice>}
      {classified && <FilterTabs label="Tipo de mapa" value={view} onChange={setView} tabs={[{ id: 'classes', label: 'Cinco clases' }, { id: 'probability', label: 'Probabilidad continua' }]} />}
      {preview.error && <Notice kind="error">{preview.error}</Notice>}
      <LayerMap layers={layers} label="Mapa de susceptibilidad" onPick={classified ? ask : undefined} point={point} />
      {map && <>
        <OpacityControl value={opacity} onChange={setOpacity} />
        {map.kind === 'classes' ? <><ClassFilter classes={map.classes} colors={map.scale.colors} filter={filter} /><ClassLegend map={map} /></> : <Legend name="Probabilidad relativa" unit="0 a 1" scale={map.scale} />}
      </>}
      <Notice kind="info" title="Cómo interpretar">Indica qué zonas se parecen más a los lugares con registros. No dice cuándo habrá una inundación, no es una alerta oficial y no usa precipitación. El agua y lo que está fuera del perímetro aparecen sin color.</Notice>
      {classified && <PointExplanation point={point} state={explained} onAsk={ask} />}
      {model.model_shap?.length > 0 && <Importance shap={model.model_shap} variables={variables} />}

      <section className="card min-w-0">
        <div className="table-wrapper" role="region" aria-labelledby="tabla-vif" tabIndex={0}>
          <table className="data-table">
            <caption id="tabla-vif">Multicolinealidad (umbral de VIF: {fmtNumber(model.parameters.vif_threshold, 1)})</caption>
            <thead><tr><th scope="col">Variable</th><th scope="col">En el modelo</th><th scope="col">VIF</th><th scope="col">Excluida en particiones</th></tr></thead>
            <tbody>{variables.map((v) => <tr key={v.code}>
              <th scope="row">{v.name}</th>
              <td data-label="En el modelo">{v.included ? 'Sí' : v.reason === 'constant' ? 'No: es constante' : 'No: redundante'}</td>
              <td className="num" data-label="VIF">{v.vif == null ? (v.reason === 'collinear' ? 'Infinito' : '—') : fmtNumber(v.vif, 2)}</td>
              <td className="num" data-label="Excluida en particiones">{v.excluded_in_folds} de 5</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>

      {classified && <section className="card min-w-0 space-y-3">
        <h2 className="text-lg font-bold">Exportar y publicar</h2>
        <div className="flex flex-wrap gap-2">
          <Link className="btn-secondary" to={`/tecnico/modelos/${model.id}/reporte`}><FileText size={18} aria-hidden="true" />Ver reporte</Link>
          <button type="button" className="btn-secondary" onClick={exportGeoJson} disabled={exporting}>{exporting ? <span className="spinner" aria-hidden="true" /> : <Download size={18} aria-hidden="true" />}Descargar clases en GeoJSON</button>
        </div>
        <PublishPanel model={model} onChange={() => load(true)} />
      </section>}

      <section className="card min-w-0">
        <h2 className="mb-3 text-lg font-bold">Archivos</h2>
        <ul className="divide-y divide-line">
          {files.map((f) => <li key={f.object_path} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">
            <div className="min-w-0 flex-1 basis-56">
              <p className="font-semibold">{f.label} <span className="num font-normal text-muted">{fmtBytes(f.size_bytes)}</span></p>
              <p className="num break-all text-[13px] text-muted">SHA-256 {f.sha256}</p>
            </div>
            <button type="button" className="btn-secondary" onClick={() => download(f)}><Download size={18} aria-hidden="true" />Descargar<span className="sr-only"> {f.label}</span></button>
          </li>)}
        </ul>
      </section>
    </>}

    <section className="card min-w-0">
      <h2 className="mb-3 text-lg font-bold">Trazabilidad</h2>
      <ul className="space-y-1">
        <li>Variables: <Link className="font-semibold text-plano underline" to={`/tecnico/variables/${model.variables_run_id}`}>cálculo utilizado</Link></li>
        {model.model_inputs.map((i) => <li key={i.role} className="break-words">{INPUT_ROLE[i.role]}: <Link className="font-semibold text-plano underline" to={`/tecnico/capas/${i.layer_versions.id}`}>{i.layer_versions.layers.name} v{i.layer_versions.version_number}</Link></li>)}
        {done && <li>Muestra: <span className="num">{summary.positive_cells}</span> celdas inundadas y <span className="num">{summary.negative_cells_per_draw}</span> no inundadas por sorteo; {fmtNumber(summary.records.used, 0)} de {fmtNumber(summary.records.records, 0)} registros utilizados</li>}
        {done && <li>Área evaluada: {fmtNumber(summary.valid_cells, 0)} celdas; agua excluida: {fmtNumber(summary.water_cells, 0)}</li>}
        {MODEL_PARAMETERS.map((p) => <li key={p.key}>{p.label}: <span className="num">{model.parameters[p.key]}</span></li>)}
        {model.processing_info?.software && <li>LightGBM <span className="num">{model.processing_info.software.lightgbm}</span> · tiempo: <span className="num">{fmtNumber(model.processing_info.seconds, 1)} s</span></li>}
      </ul>
    </section>
  </div>
}
