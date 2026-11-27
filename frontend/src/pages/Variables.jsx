import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Calculator, ChevronRight, Layers as LayersIcon } from 'lucide-react'
import { Empty, Field, ListSkeleton, Notice, PageHeader, RefreshButton, TestBadge, useLoad, usePolling } from '../components/ui'
import { computeVariables, wakeApi } from '../lib/api'
import { fmtDate, fmtNumber } from '../lib/labels'
import { RUN_STATUS, isRunning } from '../lib/variables'
import { supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const INPUTS = [
  ['elevation', 'elevation_version_id', 'Modelo de elevación', 'Genera elevación, pendiente, TWI y SPI.'],
  ['satellite', 'satellite_version_id', 'Imagen Sentinel-2', 'Genera NDVI y NDBI. Requiere las bandas B04, B08 y B11.'],
  ['waterways', 'waterways_version_id', 'Capa de cauces', 'Genera distancia a cauces y densidad de drenaje.'],
  ['road_network', 'road_network_version_id', 'Capa de red vial', 'Genera distancia a vías y densidad vial.']
]

async function fetchPage() {
  const [runs, versions, grid] = await Promise.all([
    unwrap(supabase.from('analysis_runs')
      .select('id, status, is_test_material, parameters, grid_id, created_at, run_inputs(role, layer_versions(version_number, layers(name))), run_variables(code)')
      .order('created_at', { ascending: false }).limit(50), 'No se pudieron leer los cálculos.'),
    unwrap(supabase.from('layer_versions')
      .select('id, version_number, is_test_material, created_at, layers!inner(name, category)')
      .eq('status', 'valid').in('layers.category', INPUTS.map(([role]) => role))
      .order('created_at', { ascending: false })),
    unwrap(supabase.rpc('reference_grid'))
  ])
  return { runs, versions, grid }
}

export default function Variables() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const { data, error, loading, load } = useLoad(fetchPage, [])
  const [choice, setChoice] = useState({})
  const [radius, setRadius] = useState('500')
  const [resolution, setResolution] = useState('30')
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState('')
  const runs = data?.runs || []
  const active = runs.some(isRunning)
  usePolling(active, () => load(true), 4000)
  usePolling(active, wakeApi, 60000)

  const options = (role) => (data?.versions || []).filter((v) => v.layers.category === role)
  // Por defecto, la capa real más reciente de cada tipo; el material de prueba solo si no hay otra.
  const selected = (role) => choice[role] ?? (options(role).find((v) => !v.is_test_material) || options(role)[0])?.id ?? ''
  const nothing = INPUTS.every(([role]) => !selected(role))

  const submit = async (event) => {
    event.preventDefault()
    setSending(true); setFailure('')
    try {
      const body = { density_radius_m: Number(radius), hydrology_resolution_m: Number(resolution) }
      INPUTS.forEach(([role, key]) => { if (selected(role)) body[key] = selected(role) })
      const created = await computeVariables(body)
      navigate(`/tecnico/variables/${created.run_id}`)
    } catch (e) { setFailure(e.message); setSending(false) }
  }

  return <>
    <PageHeader title="Variables geoespaciales" subtitle="Terreno, índices espectrales, distancias y densidades sobre la cuadrícula de 12,5 m." actions={<RefreshButton onClick={() => load()} loading={loading} />} />
    {error && <div className="mb-4"><Notice kind="error">{error}</Notice></div>}
    {loading && !data && <ListSkeleton />}

    {data && can('layers.process') && (!data.grid
      ? <div className="mb-5"><Notice kind="info" title="Falta la cuadrícula">Importa primero un perímetro urbano.</Notice></div>
      : data.versions.length === 0
        ? <div className="mb-5"><Notice kind="info" title="Faltan capas de entrada">Importa un modelo de elevación, una imagen Sentinel-2, cauces o red vial.</Notice></div>
        : <form onSubmit={submit} className="card mb-6 space-y-4">
          <h2 className="text-lg font-bold">Nuevo cálculo</h2>
          {data.grid.is_test_material && <Notice kind="warn">La cuadrícula de referencia es de prueba: los resultados no sirven para el estudio.</Notice>}
          <div className="grid gap-4 sm:grid-cols-2">
            {INPUTS.map(([role, , label, hint]) => <Field key={role} id={role} label={label} as="select" hint={hint} value={selected(role)} onChange={(e) => setChoice((c) => ({ ...c, [role]: e.target.value }))}>
              <option value="">No incluir</option>
              {options(role).map((v) => <option key={v.id} value={v.id}>{v.layers.name} · v{v.version_number}{v.is_test_material ? ' (prueba)' : ''}</option>)}
            </Field>)}
          </div>
          {selected('elevation') && <Field id="resolution" label="Resolución del análisis del terreno (m)" type="number" inputMode="decimal" min={12.5} max={90} step={0.5} required value={resolution} onChange={(e) => setResolution(e.target.value)} hint="30 m corresponde al dato de origen del DEM ALOS. Una cifra menor no añade detalle real." error="Escribe un valor entre 12,5 y 90." />}
          <Field id="radius" label="Radio de densidad (m)" type="number" inputMode="numeric" min={100} max={2000} step={50} required value={radius} onChange={(e) => setRadius(e.target.value)} hint="Entre 100 y 2000 m. 500 m es un valor inicial: confírmalo con quien asesore la hidrología." error="Escribe un valor entre 100 y 2000, en pasos de 50." />
          {failure && <Notice kind="error">{failure}</Notice>}
          {nothing && <p className="text-sm text-muted">Elige al menos una capa.</p>}
          <button type="submit" className="btn-primary w-full sm:w-auto" disabled={sending || nothing || active}>{sending ? <span className="spinner" aria-hidden="true" /> : <Calculator size={20} aria-hidden="true" />}Calcular variables</button>
          {active && <p className="text-sm text-muted">Hay un cálculo en curso; espera a que termine.</p>}
        </form>)}

    {data && runs.length === 0 && <Empty icon={LayersIcon} title="Todavía no hay cálculos">Los resultados aparecerán aquí con sus entradas y parámetros.</Empty>}
    <ul className="space-y-3">
      {runs.map((run) => <li key={run.id}>
        <Link to={`/tecnico/variables/${run.id}`} className="panel flex items-center gap-3 p-4 transition-colors hover:border-plano/60">
          <div className="min-w-0 flex-1">
            <p className="break-words font-bold">{run.run_inputs.map((i) => `${i.layer_versions.layers.name} v${i.layer_versions.version_number}`).join(' + ')}</p>
            <p className="num text-sm text-muted">{fmtDate(run.created_at)} · radio {fmtNumber(run.parameters.density_radius_m, 0)} m</p>
            <p className="mt-2 flex flex-wrap gap-1.5">
              <span className={`badge ${RUN_STATUS[run.status].tone}`} data-run-status={run.status}>{isRunning(run) && <span className="spinner" aria-hidden="true" />}{RUN_STATUS[run.status].label}</span>
              {run.run_variables.length > 0 && <span className="badge bg-plano-50 text-plano">{run.run_variables.length} variables</span>}
              {run.is_test_material && <TestBadge />}
              {data.grid && run.grid_id !== data.grid.id && <span className="badge bg-sand text-sand-ink">Cuadrícula anterior</span>}
            </p>
          </div>
          <ChevronRight className="shrink-0 text-plano" aria-hidden="true" />
        </Link>
      </li>)}
    </ul>
  </>
}
