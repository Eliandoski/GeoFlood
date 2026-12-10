// RF-012 · Reporte imprimible (o PDF desde el navegador) con fecha, área y versión del modelo.
import { useParams } from 'react-router-dom'
import { Printer } from 'lucide-react'
import { usePreview } from '../components/preview'
import { Empty, ListSkeleton, Notice, PageHeader, useLoad } from '../components/ui'
import { CATEGORIES, fmtDate, fmtDay, fmtNumber } from '../lib/labels'
import { MODEL_PARAMETERS } from '../lib/models'
import { VARIABLE_ORDER } from '../lib/variables'
import { supabase, unwrap } from '../lib/supabase'

const SOURCE = 'layer_versions(version_number, source_date, license_terms, layers(name, category), data_sources(name, organization))'

async function fetchReport(id) {
  const model = await unwrap(supabase.from('models')
    .select(`*, model_inputs(role, ${SOURCE}), analysis_runs(created_at, run_inputs(role, ${SOURCE})), model_variables(*), model_shap(*), maps(*)`)
    .eq('id', id).maybeSingle(), 'No se pudo leer el modelo.')
  return { model }
}

const number = (value) => fmtNumber(value, 3)

function Table({ caption, head, rows }) {
  return <table className="mt-4 w-full border-collapse text-[14px] [&_td]:border [&_td]:border-line [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-line [&_th]:px-2 [&_th]:py-1 [&_th]:text-left">
    <caption className="mb-1 text-left font-bold">{caption}</caption>
    <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
    <tbody>{rows.map((cells, i) => <tr key={i}>{cells.map((cell, j) => j === 0 ? <th key={j} scope="row">{cell}</th> : <td key={j} className="num">{cell}</td>)}</tr>)}</tbody>
  </table>
}

export default function ModelReport() {
  const { id } = useParams()
  const { data, error, loading } = useLoad(() => fetchReport(id), [id])
  const model = data?.model
  const map = model?.maps?.find((m) => m.kind === 'classes')
  const preview = usePreview(map)
  const back = `/tecnico/modelos/${id}`

  if (loading && !data) return <><PageHeader title="Reporte" back={back} /><ListSkeleton /></>
  if (error) return <><PageHeader title="Reporte" back={back} /><Notice kind="error">{error}</Notice></>
  if (!model || !map) return <><PageHeader title="Reporte" back={back} /><Empty title="Este modelo no tiene datos para un reporte" /></>

  const s = model.summary
  const cellArea = (model.processing_info?.grid?.resolution_m || 12.5) ** 2 / 1e6
  const variables = [...model.model_variables].sort((a, b) => VARIABLE_ORDER.indexOf(a.code) - VARIABLE_ORDER.indexOf(b.code))
  const shap = [...(model.model_shap || [])].sort((a, b) => b.mean_abs - a.mean_abs)
  const name = Object.fromEntries(variables.map((v) => [v.code, v.name]))
  // Una capa puede ser entrada del cálculo y del modelo: se lista una vez.
  const sources = [...new Map([...model.analysis_runs.run_inputs, ...model.model_inputs]
    .map((i) => [`${i.layer_versions.layers.name}-${i.layer_versions.version_number}`, i.layer_versions])).values()]

  return <article className="max-w-3xl space-y-4">
    <div className="print:hidden">
      <PageHeader title="Reporte del modelo" back={back} actions={<button type="button" className="btn-primary" onClick={() => window.print()} disabled={!preview.url}><Printer size={18} aria-hidden="true" />Imprimir o guardar PDF</button>} />
    </div>

    <header>
      <h1 className="text-[24px] font-extrabold">GeoFlood-AI · Susceptibilidad a inundaciones, ciudad de Esmeraldas</h1>
      <p className="mt-1">Modelo {model.number} · generado el {fmtDate(model.finished_at)} · identificador <span className="num break-all">{model.id}</span></p>
    </header>
    <p className="rounded-lg border-2 border-mark p-3 font-semibold">{s.target.met
      ? 'Modelo aceptado: cumple la meta de AUC-ROC y Brier.'
      : `MODELO NO ACEPTADO: AUC-ROC ${number(s.auc.mean)} y Brier ${number(s.brier.mean)} no cumplen la meta (AUC ≥ ${fmtNumber(s.target.min_auc, 2)}, Brier ≤ ${fmtNumber(s.target.max_brier, 2)}). Resultado preliminar: no usar para decidir.`}</p>
    <p>La susceptibilidad indica qué zonas se parecen más a los lugares con registros. No indica cuándo ocurrirá una inundación, no es una alerta oficial y no considera precipitación.</p>

    <section>
      <h2 className="text-lg font-bold">Área</h2>
      <p>Área evaluada: {fmtNumber(s.valid_cells * cellArea, 2)} km² ({fmtNumber(s.valid_cells, 0)} celdas de 12,5 m). Agua excluida: {fmtNumber(s.water_cells * cellArea, 2)} km².</p>
      {preview.url ? <img src={preview.url} alt="Mapa de cinco clases de susceptibilidad" className="mx-auto mt-3 max-h-[520px] w-auto border border-line" /> : <p className="text-muted">Cargando el mapa…</p>}
      <p className="text-sm text-muted">Norte arriba. Más oscuro = clase más alta.</p>
      <Table caption="Cinco clases (Jenks)" head={['Clase', 'Probabilidad relativa', 'km²', '% del área']}
        rows={map.classes.map((c, i) => [<><span className="mr-2 inline-block h-3 w-5 align-middle" style={{ background: map.scale.colors[i], printColorAdjust: 'exact', WebkitPrintColorAdjust: 'exact' }} />{c.class}. {c.name}</>, `${number(c.from)} a ${number(c.to)}`, fmtNumber(c.area_km2, 2), fmtNumber(c.pct, 1)])} />
    </section>

    <section>
      <h2 className="text-lg font-bold">Evaluación</h2>
      <p>Cinco particiones espaciales, {model.parameters.repetitions} sorteos. AUC-ROC {number(s.auc.mean)} ({number(s.auc.min)} a {number(s.auc.max)}); Brier {number(s.brier.mean)} ({number(s.brier.min)} a {number(s.brier.max)}); referencia sin información {number(s.brier_baseline)}. Muestra: {s.positive_cells} celdas con registros.</p>
      <Table caption="Por partición (media de los sorteos)" head={['Partición', 'Inundadas', 'AUC-ROC', 'Brier']} rows={s.folds.map((f) => [f.fold + 1, f.positives, number(f.auc.mean), number(f.brier.mean)])} />
      <Table caption="Variables" head={['Variable', 'En el modelo', 'VIF', 'Importancia SHAP']} rows={variables.map((v) => [v.name, v.included ? 'Sí' : 'No', v.vif == null ? '—' : fmtNumber(v.vif, 2), shap.find((x) => x.code === v.code) ? `${fmtNumber(100 * shap.find((x) => x.code === v.code).share, 1)} %` : '—'])} />
      {shap.length > 0 && <p className="mt-2 text-sm">Mayor peso: {shap.slice(0, 3).map((x) => name[x.code]).join(', ')}. SHAP explica el modelo, no demuestra causas.</p>}
    </section>

    <section>
      <h2 className="text-lg font-bold">Observaciones</h2>
      <ul className="list-disc pl-5">{model.warnings.map((w, i) => <li key={i}>{w.message}</li>)}</ul>
    </section>

    <section>
      <h2 className="text-lg font-bold">Fuentes y condiciones de uso</h2>
      <ul className="list-disc space-y-1 pl-5">{sources.map((v) => <li key={`${v.layers.name}-${v.version_number}`} className="break-words"><strong>{v.layers.name} v{v.version_number}</strong> ({CATEGORIES[v.layers.category]?.label}): {v.data_sources.name}{v.data_sources.organization ? `, ${v.data_sources.organization}` : ''}; {fmtDay(v.source_date)}. {v.license_terms || 'Sin condiciones registradas.'}</li>)}</ul>
    </section>

    <section className="text-sm">
      <h2 className="text-lg font-bold">Reproducibilidad</h2>
      <p>{MODEL_PARAMETERS.map((p) => `${p.label}: ${model.parameters[p.key]}`).join(' · ')}</p>
      <p>LightGBM {model.processing_info?.software?.lightgbm}; GeoFlood-AI {model.processing_info?.software?.geoflood}. Fecha del cálculo de variables: {fmtDate(model.analysis_runs.created_at)}</p>
    </section>
  </article>
}
