import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Layers, LogIn } from 'lucide-react'
import LayerMap from '../components/LayerMap'
import { Brand } from '../components/Shell'
import { Empty, ListSkeleton, Notice, RefreshButton, useLoad } from '../components/ui'
import { CATEGORIES, fmtDay } from '../lib/labels'
import { LAYER_STYLE } from '../lib/tiles'
import { fetchGeometry, supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

// Visor público: sin cuenta. Solo usa las dos funciones que devuelven capas publicadas.
export default function PublicViewer() {
  const { session } = useAuth()
  const { data: layers, error, loading, load } = useLoad(
    () => unwrap(supabase.rpc('published_layers'), 'No se pudieron cargar las capas publicadas.'), [])
  const [hidden, setHidden] = useState(() => new Set())
  const [geometries, setGeometries] = useState({})
  const [geometryError, setGeometryError] = useState('')

  useEffect(() => {
    let alive = true
    setGeometryError('')
    ;(layers || []).filter((l) => !hidden.has(l.version_id) && !geometries[l.version_id]).forEach((l) => {
      fetchGeometry('published_layer_geojson', l.version_id)
        .then((data) => alive && setGeometries((g) => ({ ...g, [l.version_id]: data })))
        .catch(() => alive && setGeometryError(`No se pudo dibujar «${l.layer_name}».`))
    })
    return () => { alive = false }
  }, [layers, hidden]) // eslint-disable-line react-hooks/exhaustive-deps

  const visible = (layers || [])
    .filter((l) => !hidden.has(l.version_id) && geometries[l.version_id])
    .map((l) => ({ id: l.version_id, name: l.layer_name, category: l.category, data: geometries[l.version_id] }))
  const toggle = (id) => setHidden((current) => { const next = new Set(current); next.has(id) ? next.delete(id) : next.add(id); return next })

  return <div className="min-h-[100dvh]">
    <header className="plano-grid pt-safe text-white">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4">
        <Link to="/"><Brand /></Link>
        <Link to={session ? '/tecnico' : '/acceso'} className="btn-ghost -mr-3 text-white hover:bg-white/10"><LogIn size={18} aria-hidden="true" />{session ? 'Panel técnico' : 'Acceso técnico'}</Link>
      </div>
    </header>

    <main className="rise mx-auto max-w-6xl px-4 pb-10 pt-5">
      <h1 className="text-[28px] font-extrabold sm:text-[34px]">Capas geográficas de Esmeraldas</h1>
      <p className="mt-1 max-w-2xl text-muted">Información publicada para estudiar la susceptibilidad a inundaciones en la zona urbana.</p>

      <div className="mt-5 grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0">
          <LayerMap layers={visible} className="map lg:!h-[620px]" label="Mapa público de capas publicadas" />
        </div>
        <section aria-labelledby="titulo-capas" className="min-w-0 space-y-3">
          <div className="flex items-center justify-between gap-2"><h2 id="titulo-capas" className="text-lg font-bold">Capas publicadas</h2><RefreshButton onClick={() => { setGeometries({}); load() }} loading={loading} /></div>
          {error && <Notice kind="error">{error}</Notice>}
          {geometryError && <Notice kind="error">{geometryError}</Notice>}
          {loading && !layers && <ListSkeleton rows={2} />}
          {layers?.length === 0 && <Empty icon={Layers} title="Todavía no hay capas publicadas">Cuando el equipo técnico publique el perímetro oficial u otra capa, aparecerá aquí.</Empty>}
          <ul className="space-y-3">
            {layers?.map((l) => <li key={l.version_id} className="panel p-4">
              <label className="flex cursor-pointer items-start gap-3">
                <input type="checkbox" className="mt-1 h-5 w-5 shrink-0" checked={!hidden.has(l.version_id)} onChange={() => toggle(l.version_id)} />
                <span className="min-w-0 flex-1">
                  <span className="block break-words font-bold">{l.layer_name}</span>
                  <span className="mt-1 flex items-center gap-2 text-sm text-muted"><span aria-hidden="true" className="inline-block h-3 w-5 rounded-sm border-2" style={{ borderColor: LAYER_STYLE[l.category]?.color, background: `${LAYER_STYLE[l.category]?.fillColor || '#ffffff'}33` }} />{CATEGORIES[l.category]?.label} · versión {l.version_number}</span>
                </span>
              </label>
              <details className="mt-2 text-sm">
                <summary className="cursor-pointer py-1 font-semibold text-plano">Fuente y condiciones de uso</summary>
                <p className="mt-1 break-words">{l.source_name}{l.source_organization ? ` · ${l.source_organization}` : ''}</p>
                <p className="text-muted">Fecha de la fuente: {fmtDay(l.source_date)}</p>
                <p className="mt-1 break-words text-muted">{l.license_terms}</p>
                {/^https?:\/\//i.test(l.source_url || '') && <a className="mt-1 block break-all font-semibold text-plano underline" href={l.source_url} target="_blank" rel="noreferrer">Abrir la fuente</a>}
              </details>
            </li>)}
          </ul>
          <Notice kind="info" title="Cómo leer este visor">Todavía no se publican mapas de susceptibilidad. Cuando existan, indicarán la propensión de una zona a inundarse, no cuándo ocurrirá un evento. Este visor no emite alertas: ante una emergencia llama al ECU 911.</Notice>
        </section>
      </div>
    </main>
  </div>
}
