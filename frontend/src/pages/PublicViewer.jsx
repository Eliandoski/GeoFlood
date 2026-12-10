import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Layers, LogIn } from 'lucide-react'
import { ClassFilter, useClassFilter } from '../components/ClassFilter'
import LayerMap from '../components/LayerMap'
import { OpacityControl, usePreview } from '../components/preview'
import { Brand } from '../components/Shell'
import { Empty, ListSkeleton, Notice, RefreshButton, useLoad } from '../components/ui'
import { API_URL } from '../lib/env'
import { CATEGORIES, fmtDate, fmtDay, fmtNumber } from '../lib/labels'
import { LAYER_STYLE } from '../lib/tiles'
import { fetchGeometry, supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

// Visor público: sin cuenta. Solo usa las dos funciones que devuelven capas publicadas.
export default function PublicViewer() {
  const { session } = useAuth()
  const { data: layers, error, loading, load } = useLoad(
    () => unwrap(supabase.rpc('published_layers'), 'No se pudieron cargar las capas publicadas.'), [])
  const [choice, setChoice] = useState({})
  const [geometries, setGeometries] = useState({})
  const [geometryError, setGeometryError] = useState('')
  const published = useLoad(() => unwrap(supabase.rpc('published_map'), 'No se pudo cargar el mapa publicado.'), [])
  const map = published.data
  const preview = usePreview(map)
  const filter = useClassFilter(preview.url, map?.colors)
  const [opacity, setOpacity] = useState(0.7)
  // Con un mapa publicado las capas empiezan apagadas para que no lo tapen.
  const onByDefault = !published.loading && !map
  const isOn = (id) => choice[id] ?? onByDefault

  useEffect(() => {
    let alive = true
    setGeometryError('')
    ;(layers || []).filter((l) => isOn(l.version_id) && !geometries[l.version_id]).forEach((l) => {
      fetchGeometry('published_layer_geojson', l.version_id)
        .then((data) => alive && setGeometries((g) => ({ ...g, [l.version_id]: data })))
        .catch(() => alive && setGeometryError(`No se pudo dibujar «${l.layer_name}».`))
    })
    return () => { alive = false }
  }, [layers, choice, onByDefault]) // eslint-disable-line react-hooks/exhaustive-deps

  const vectors = (layers || [])
    .filter((l) => isOn(l.version_id) && geometries[l.version_id])
    .map((l) => ({ id: l.version_id, name: l.layer_name, category: l.category, data: geometries[l.version_id] }))
  const visible = [
    ...(map && filter.image ? [{ id: `map-${map.model_id}`, image: filter.image, bounds: map.preview_bounds, opacity }] : []),
    ...vectors
  ]
  const toggle = (id) => setChoice((current) => ({ ...current, [id]: !isOn(id) }))

  return <div className="min-h-[100dvh]">
    <header className="plano-grid pt-safe text-white">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4">
        <Link to="/"><Brand /></Link>
        <Link to={session ? '/tecnico' : '/acceso'} className="btn-ghost -mr-3 text-white hover:bg-white/10"><LogIn size={18} aria-hidden="true" />{session ? 'Panel técnico' : 'Acceso técnico'}</Link>
      </div>
    </header>

    <main className="rise mx-auto max-w-6xl px-4 pb-10 pt-5">
      <h1 className="text-[28px] font-extrabold sm:text-[34px]">{map ? 'Susceptibilidad a inundaciones en Esmeraldas' : 'Capas geográficas de Esmeraldas'}</h1>
      <p className="mt-1 max-w-2xl text-muted">{map ? <>Modelo {map.number} · generado el <span className="num">{fmtDate(map.generated_at)}</span></> : 'Información publicada para estudiar la susceptibilidad a inundaciones en la zona urbana.'}</p>

      {map && map.accepted !== true && <div className="mt-4"><Notice kind="error" title="Mapa preliminar: no está validado">Este modelo no alcanzó la calidad exigida (AUC-ROC {fmtNumber(map.auc, 3)} y Brier {fmtNumber(map.brier, 3)}; se pide al menos 0,92 y como máximo 0,10). Sirve para probar el sistema: no decidas con él si una zona es segura.</Notice></div>}

      <div className="mt-5 grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0 space-y-3">
          <LayerMap layers={visible} className="map lg:!h-[620px]" label="Mapa público de capas publicadas" />
          {published.error && <Notice kind="error">{published.error}</Notice>}
          {preview.error && <Notice kind="error">{preview.error}</Notice>}
          {map && <>
            <OpacityControl value={opacity} onChange={setOpacity} />
            <ClassFilter classes={map.classes} colors={map.colors} filter={filter} />
            <details className="card min-w-0 text-sm">
              <summary className="cursor-pointer font-bold">Cómo se obtuvo este mapa y sus fuentes</summary>
              <p className="mt-2">Modelo estadístico evaluado en zonas separadas (AUC-ROC <span className="num">{fmtNumber(map.auc, 3)}</span>, Brier <span className="num">{fmtNumber(map.brier, 3)}</span>). No usa precipitación. Las clases comparan zonas entre sí: no son la probabilidad real de que se inunden.</p>
              <ul className="mt-2 list-disc space-y-1 pl-5">{map.sources.map((s) => <li key={`${s.layer}-${s.source_date}`} className="break-words">{s.layer}: {s.source}{s.organization ? `, ${s.organization}` : ''} ({fmtDay(s.source_date)}). {s.license_terms}</li>)}</ul>
            </details>
          </>}
        </div>
        <section aria-labelledby="titulo-capas" className="min-w-0 space-y-3">
          <div className="flex items-center justify-between gap-2"><h2 id="titulo-capas" className="text-lg font-bold">Capas publicadas</h2><RefreshButton onClick={() => { setGeometries({}); load(); published.load() }} loading={loading} /></div>
          {error && <Notice kind="error">{error}</Notice>}
          {geometryError && <Notice kind="error">{geometryError}</Notice>}
          {loading && !layers && <ListSkeleton rows={2} />}
          {layers?.length === 0 && <Empty icon={Layers} title="Todavía no hay capas publicadas">Cuando el equipo técnico publique el perímetro oficial u otra capa, aparecerá aquí.</Empty>}
          <ul className="space-y-3">
            {layers?.map((l) => <li key={l.version_id} className="panel p-4">
              <label className="flex cursor-pointer items-start gap-3">
                <input type="checkbox" className="mt-1 h-5 w-5 shrink-0" checked={isOn(l.version_id)} onChange={() => toggle(l.version_id)} />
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
          <Notice kind="info" title="Cómo leer este visor">{map ? 'El mapa indica la propensión relativa de cada zona a inundarse, no cuándo ocurrirá un evento. Que una zona tenga una clase baja no garantiza que no se inunde.' : 'Todavía no hay un mapa de susceptibilidad publicado.'} Este visor no emite alertas: ante una emergencia llama al ECU 911.</Notice>
          {API_URL && <details className="card min-w-0 text-sm">
            <summary className="cursor-pointer font-bold">Usar en un programa SIG (WMS y WFS)</summary>
            <p className="mt-2">Añade estas direcciones en QGIS u otro programa. Solo incluyen lo publicado.</p>
            {[['WMS (imágenes)', `${API_URL}/ogc/wms?service=WMS&request=GetCapabilities`], ['WFS (entidades)', `${API_URL}/ogc/wfs?service=WFS&request=GetCapabilities`]].map(([label, url]) => <p key={label} className="mt-2"><span className="font-semibold">{label}</span><a className="num block break-all text-plano underline" href={url} target="_blank" rel="noreferrer">{url}</a></p>)}
          </details>}
        </section>
      </div>
    </main>
  </div>
}
