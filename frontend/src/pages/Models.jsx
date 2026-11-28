import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Brain, ChevronRight } from 'lucide-react'
import { Empty, Field, ListSkeleton, Notice, PageHeader, PublishedBadge, RefreshButton, TestBadge, useLoad, usePolling } from '../components/ui'
import { trainModel, wakeApi } from '../lib/api'
import { fmtDate, fmtNumber } from '../lib/labels'
import { MODEL_DEFAULTS, MODEL_PARAMETERS, MODEL_STATUS, verdict } from '../lib/models'
import { isRunning } from '../lib/variables'
import { supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const LAYERS = [
  ['flood_inventory', 'flood_inventory_version_id', 'Inventario de inundaciones', 'Sus registros son los ejemplos de celdas inundadas.', 'Elige el inventario'],
  ['water_mask', 'water_mask_version_id', 'Máscara de agua', 'Capa SCL de Sentinel-2. Excluye el agua del entrenamiento y del mapa.', 'Sin máscara'],
  ['waterways', 'waterways_version_id', 'Cauces', 'Sus polígonos de río también se excluyen como agua.', 'No incluir']
]

async function fetchPage() {
  const [models, runs, versions, grid] = await Promise.all([
    unwrap(supabase.from('models')
      .select('id, number, status, is_test_material, summary, created_at, published_at, variables_run_id')
      .order('created_at', { ascending: false }).limit(50), 'No se pudieron leer los modelos.'),
    unwrap(supabase.from('analysis_runs')
      .select('id, is_test_material, grid_id, created_at, parameters, run_variables(code)')
      .eq('status', 'succeeded').order('created_at', { ascending: false }).limit(50)),
    unwrap(supabase.from('layer_versions')
      .select('id, version_number, is_test_material, created_at, layers!inner(name, category)')
      .eq('status', 'valid').in('layers.category', LAYERS.map(([role]) => role))
      .order('created_at', { ascending: false })),
    unwrap(supabase.rpc('reference_grid'))
  ])
  // Solo sirven los cálculos hechos sobre la cuadrícula vigente; primero los más completos.
  const usable = runs.filter((run) => run.grid_id === grid?.id && run.run_variables.length >= 2)
    .sort((a, b) => b.run_variables.length - a.run_variables.length)
  return { models, runs: usable, versions, grid }
}

export default function Models() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const { data, error, loading, load } = useLoad(fetchPage, [])
  const [choice, setChoice] = useState({})
  const [parameters, setParameters] = useState(() => Object.fromEntries(Object.entries(MODEL_DEFAULTS).map(([k, v]) => [k, String(v)])))
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState('')
  const models = data?.models || []
  const active = models.some(isRunning)
  usePolling(active, () => load(true), 4000)
  usePolling(active, wakeApi, 60000)

  const options = (role) => (data?.versions || []).filter((v) => v.layers.category === role)
  // Por defecto, la capa real más reciente de cada tipo; el material de prueba solo si no hay otra.
  const selected = (role) => choice[role] ?? (options(role).find((v) => !v.is_test_material) || options(role)[0])?.id ?? ''
  const run = choice.run ?? (data?.runs.find((r) => !r.is_test_material) || data?.runs[0])?.id ?? ''

  const submit = async (event) => {
    event.preventDefault()
    setSending(true); setFailure('')
    try {
      const body = { variables_run_id: run, ...Object.fromEntries(Object.entries(parameters).map(([k, v]) => [k, Number(v)])) }
      LAYERS.forEach(([role, key]) => { if (selected(role)) body[key] = selected(role) })
      const created = await trainModel(body)
      navigate(`/tecnico/modelos/${created.model_id}`)
    } catch (e) { setFailure(e.message); setSending(false) }
  }

  const ready = data && data.runs.length > 0 && options('flood_inventory').length > 0

  return <>
    <PageHeader title="Modelo de susceptibilidad" subtitle="LightGBM validado con cinco particiones espaciales." actions={<RefreshButton onClick={() => load()} loading={loading} />} />
    {error && <div className="mb-4"><Notice kind="error">{error}</Notice></div>}
    {loading && !data && <ListSkeleton />}

    {data && can('layers.process') && (!ready
      ? <div className="mb-5"><Notice kind="info" title="Faltan entradas">Se necesita un cálculo de variables terminado sobre la cuadrícula vigente y un inventario de inundaciones.</Notice></div>
      : <form onSubmit={submit} className="card mb-6 space-y-4">
        <h2 className="text-lg font-bold">Nuevo entrenamiento</h2>
        <Field id="run" label="Cálculo de variables" as="select" required value={run} onChange={(e) => setChoice((c) => ({ ...c, run: e.target.value }))}>
          {data.runs.map((r) => <option key={r.id} value={r.id}>{fmtDate(r.created_at)} · {r.run_variables.length} variables · radio {r.parameters.density_radius_m} m{r.is_test_material ? ' (prueba)' : ''}</option>)}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          {LAYERS.map(([role, , label, hint, none]) => <Field key={role} id={role} label={label} as="select" hint={hint} required={role === 'flood_inventory'} value={selected(role)} onChange={(e) => setChoice((c) => ({ ...c, [role]: e.target.value }))}>
            <option value="">{none}</option>
            {options(role).map((v) => <option key={v.id} value={v.id}>{v.layers.name} · v{v.version_number}{v.is_test_material ? ' (prueba)' : ''}</option>)}
          </Field>)}
        </div>
        {!selected('water_mask') && <Notice kind="warn">Sin máscara de agua, parte del estuario puede quedar dentro del modelo. <Link className="font-bold underline" to="/tecnico/importar">Importa la capa SCL</Link> como «Máscara de agua».</Notice>}
        <details className="rounded-xl border-[1.5px] border-line p-3.5">
          <summary className="cursor-pointer font-bold">Parámetros</summary>
          <p className="mt-2 text-sm text-muted">Los valores iniciales se fijaron antes de entrenar ningún modelo. Probar combinaciones hasta mejorar las métricas las vuelve poco fiables: registra por qué cambias algo.</p>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            {MODEL_PARAMETERS.map(({ key, label, hint, ...limits }) => <Field key={key} id={key} label={label} type="number" inputMode="decimal" required {...limits} value={parameters[key]} onChange={(e) => setParameters((p) => ({ ...p, [key]: e.target.value }))} hint={hint} error={`Escribe un valor entre ${limits.min} y ${limits.max}, en pasos de ${limits.step}.`} />)}
          </div>
        </details>
        {failure && <Notice kind="error">{failure}</Notice>}
        <button type="submit" className="btn-primary w-full sm:w-auto" disabled={sending || active || !run || !selected('flood_inventory')}>{sending ? <span className="spinner" aria-hidden="true" /> : <Brain size={20} aria-hidden="true" />}Entrenar modelo</button>
        {active && <p className="text-sm text-muted">Hay un entrenamiento en curso; espera a que termine.</p>}
      </form>)}

    {data && models.length === 0 && <Empty icon={Brain} title="Todavía no hay modelos">Los resultados aparecerán aquí con sus métricas y entradas.</Empty>}
    <ul className="space-y-3">
      {models.map((model) => {
        const result = verdict(model)
        return <li key={model.id}>
          <Link to={`/tecnico/modelos/${model.id}`} className="panel flex items-center gap-3 p-4 transition-colors hover:border-plano/60">
            <div className="min-w-0 flex-1">
              <p className="font-bold">Modelo {model.number} <span className="num font-normal text-muted">· {fmtDate(model.created_at)}</span></p>
              {model.status === 'succeeded' && <p className="num text-sm text-muted">AUC-ROC {fmtNumber(model.summary.auc?.mean, 3)} · Brier {fmtNumber(model.summary.brier?.mean, 3)}</p>}
              <p className="mt-2 flex flex-wrap gap-1.5">
                <span className={`badge ${MODEL_STATUS[model.status].tone}`} data-model-status={model.status}>{isRunning(model) && <span className="spinner" aria-hidden="true" />}{MODEL_STATUS[model.status].label}</span>
                {result && <span className={`badge ${result.tone}`}>{result.label}</span>}
                {model.published_at && <PublishedBadge />}
                {model.is_test_material && <TestBadge />}
              </p>
            </div>
            <ChevronRight className="shrink-0 text-plano" aria-hidden="true" />
          </Link>
        </li>
      })}
    </ul>
  </>
}
