// Módulo 5 · Qué ve hoy el público, y dónde se publica y se descarga cada resultado.
import { Link } from 'react-router-dom'
import { Empty, ListSkeleton, Notice, PageHeader, PublishedBadge, RefreshButton, useLoad } from '../components/ui'
import { API_URL } from '../lib/env'
import { CATEGORIES, fmtDate, fmtNumber } from '../lib/labels'
import { supabase, unwrap } from '../lib/supabase'

async function fetchPublication() {
  const [map, layers, models] = await Promise.all([
    unwrap(supabase.rpc('published_map'), 'No se pudo leer el mapa publicado.'),
    unwrap(supabase.rpc('published_layers'), 'No se pudieron leer las capas publicadas.'),
    unwrap(supabase.from('models').select('id, number, finished_at, published_at').eq('status', 'succeeded').order('number', { ascending: false }).limit(50), 'No se pudieron leer los modelos.')
  ])
  return { map, layers: layers || [], models }
}

export default function Publication() {
  const { data, error, loading, load } = useLoad(fetchPublication, [])

  return <>
    <PageHeader title="Visualización y exportación" subtitle="Lo que ve el público, los reportes, las descargas y los servicios para programas SIG." actions={<RefreshButton onClick={() => load()} loading={loading} />} />
    {error && <div className="mb-4"><Notice kind="error">{error}</Notice></div>}
    {loading && !data && <ListSkeleton />}
    {data && <div className="space-y-8">
      <section aria-labelledby="titulo-publico">
        <h2 id="titulo-publico" className="border-b-2 border-ink pb-2 text-lg font-extrabold">En el visor público ahora</h2>
        <p className="mt-3">{data.map ? <>Mapa del <Link className="font-bold text-plano underline" to={`/tecnico/modelos/${data.map.model_id}`}>modelo {data.map.number}</Link> (publicado el {fmtDate(data.map.published_at)}).{data.map.accepted !== true && ' Se muestra como preliminar.'}</> : 'Ningún mapa publicado.'}</p>
        <ul className="mt-2 list-disc pl-5">{data.layers.map((l) => <li key={l.version_id}><Link className="text-plano underline" to={`/tecnico/capas/${l.version_id}`}>{l.layer_name}</Link> <span className="text-sm text-muted">· {CATEGORIES[l.category]?.label} · {fmtNumber(l.feature_count, 0)} entidades</span></li>)}</ul>
        {data.layers.length === 0 && <p className="mt-1 text-muted">Ninguna capa publicada.</p>}
        <Link to="/mapa" className="btn-secondary mt-4">Ver el visor público</Link>
      </section>

      <section aria-labelledby="titulo-descargas">
        <h2 id="titulo-descargas" className="border-b-2 border-ink pb-2 text-lg font-extrabold">Reportes y descargas por modelo</h2>
        {data.models.length === 0 && <div className="mt-3"><Empty title="Todavía no hay modelos terminados" /></div>}
        <ul>
          {data.models.map((model) => <li key={model.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-line py-3">
            <p><span className="font-bold">Modelo {model.number}</span> <span className="text-sm text-muted">· {fmtDate(model.finished_at)}</span> {model.published_at && <PublishedBadge />}</p>
            <p className="flex flex-wrap gap-1"><Link to={`/tecnico/modelos/${model.id}/reporte`} className="btn-ghost">Reporte</Link><Link to={`/tecnico/modelos/${model.id}`} className="btn-ghost">Descargas y publicación</Link></p>
          </li>)}
        </ul>
      </section>

      {API_URL && <section aria-labelledby="titulo-sig">
        <h2 id="titulo-sig" className="border-b-2 border-ink pb-2 text-lg font-extrabold">Servicios para programas SIG</h2>
        <p className="mt-3">Solo incluyen lo publicado. Añade estas direcciones en QGIS u otro programa.</p>
        {[['WMS (imágenes)', 'wms', 'WMS'], ['WFS (entidades)', 'wfs', 'WFS']].map(([label, path, service]) => <p key={path} className="mt-2"><span className="font-bold">{label}</span><code className="block break-all text-sm">{`${API_URL}/ogc/${path}?service=${service}&request=GetCapabilities`}</code></p>)}
      </section>}
    </div>}
  </>
}
