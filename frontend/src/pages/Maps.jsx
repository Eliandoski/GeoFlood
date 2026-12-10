// Módulo 4 · Los mapas generados por cada modelo, con el reparto de sus cinco niveles.
import { Link } from 'react-router-dom'
import { Empty, ListSkeleton, Notice, PageHeader, PublishedBadge, RefreshButton, TestBadge, useLoad } from '../components/ui'
import { fmtDate, fmtNumber } from '../lib/labels'
import { verdict } from '../lib/models'
import { supabase, unwrap } from '../lib/supabase'

const fetchMaps = () => unwrap(supabase.from('models')
  .select('id, number, status, summary, finished_at, published_at, is_test_material, maps(kind, classes, scale)')
  .eq('status', 'succeeded').order('number', { ascending: false }).limit(50), 'No se pudieron leer los mapas.')

export default function Maps() {
  const { data, error, loading, load } = useLoad(fetchMaps, [])
  const models = (data || []).map((model) => ({ ...model, classified: model.maps?.find((m) => m.kind === 'classes') })).filter((m) => m.classified)

  return <>
    <PageHeader title="Mapas de susceptibilidad" subtitle="Probabilidad, cinco niveles por cortes naturales y explicación SHAP de cada modelo." actions={<RefreshButton onClick={() => load()} loading={loading} />} />
    {error && <div className="mb-4"><Notice kind="error">{error}</Notice></div>}
    {loading && !data && <ListSkeleton />}
    {data && models.length === 0 && <Empty title="Todavía no hay mapas" action={<Link to="/tecnico/modelos" className="btn-primary">Ir a entrenamiento</Link>}>Cada entrenamiento terminado genera su mapa.</Empty>}
    <ul className="space-y-5">
      {models.map((model) => {
        const result = verdict(model)
        const { classes, scale } = model.classified
        return <li key={model.id} className="card">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-extrabold">Modelo {model.number} <span className="font-normal text-muted">· {fmtDate(model.finished_at)}</span></h2>
            <p className="flex flex-wrap gap-1.5">{result && <span className={`badge ${result.tone}`}>{result.label}</span>}{model.published_at && <PublishedBadge />}{model.is_test_material && <TestBadge />}</p>
          </div>
          <div className="mt-3 flex h-6 w-full" aria-hidden="true">{classes.map((c, i) => <span key={c.class} style={{ width: `${c.pct}%`, background: scale.colors[i] }} />)}</div>
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-5">
            {classes.map((c, i) => <div key={c.class}><dt className="flex items-center gap-1.5 text-muted"><span aria-hidden="true" className="h-3 w-3 shrink-0" style={{ background: scale.colors[i] }} />{c.name}</dt><dd className="num font-bold">{fmtNumber(c.area_km2, 2)} km² · {fmtNumber(c.pct, 1)} %</dd></div>)}
          </dl>
          <Link to={`/tecnico/modelos/${model.id}`} className="btn-secondary mt-4">Abrir mapa y explicación</Link>
        </li>
      })}
    </ul>
  </>
}
