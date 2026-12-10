import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { LocateFixed, LogIn, Phone } from 'lucide-react'
import { ClassFilter, useClassFilter } from '../components/ClassFilter'
import LayerMap from '../components/LayerMap'
import PointReadout from '../components/PointReadout'
import { OpacityControl, usePreview } from '../components/preview'
import { SiteHeader, headerLink } from '../components/Shell'
import { Empty, ListSkeleton, Notice, RefreshButton, useLoad } from '../components/ui'
import { API_URL } from '../lib/env'
import { CATEGORIES, fmtDate, fmtDay, fmtNumber } from '../lib/labels'
import { MODULES } from '../lib/modules'
import { classReader } from '../lib/pointClass'
import { LAYER_STYLE } from '../lib/tiles'
import { fetchGeometry, supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const LOCATION_ERRORS = { 1: 'No diste permiso para usar tu ubicación. Toca tu zona en el mapa.', 3: 'Tu ubicación tardó demasiado. Toca tu zona en el mapa.' }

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
  const preliminary = Boolean(map) && map.accepted !== true
  const preview = usePreview(map)
  const filter = useClassFilter(preview.url, map?.colors)
  const [opacity, setOpacity] = useState(0.7)
  const [reader, setReader] = useState(null)
  const [point, setPoint] = useState(null)
  const [locating, setLocating] = useState(false)
  const [locationError, setLocationError] = useState('')
  // Con un mapa publicado las capas empiezan apagadas para que no lo tapen.
  const onByDefault = !published.loading && !map
  const isOn = (id) => choice[id] ?? onByDefault

  useEffect(() => {
    if (!preview.url || !map) return
    let alive = true
    classReader(preview.url, map.preview_bounds, map.colors).then((read) => alive && setReader({ read })).catch((e) => console.error(e))
    return () => { alive = false }
  }, [preview.url]) // eslint-disable-line react-hooks/exhaustive-deps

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

  // La ubicación se compara con la imagen del mapa en el navegador; no se guarda ni se envía.
  const locate = () => {
    setLocationError('')
    if (!navigator.geolocation) { setLocationError('Tu navegador no ofrece la ubicación. Toca tu zona en el mapa.'); return }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => { setLocating(false); setPoint({ latitude: coords.latitude, longitude: coords.longitude, located: true }) },
      (failure) => { setLocating(false); setLocationError(LOCATION_ERRORS[failure.code] || 'No se pudo obtener tu ubicación. Toca tu zona en el mapa.') },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 })
  }

  return <div className="min-h-[100dvh]">
    <SiteHeader>
      <nav aria-label="Principal" className="flex items-center gap-1">
        <a href="#como-funciona" className={headerLink}>Cómo funciona</a>
        <Link to={session ? '/tecnico' : '/acceso'} className={headerLink}><LogIn size={18} aria-hidden="true" /><span className="max-sm:sr-only">{session ? 'Panel técnico' : 'Acceso técnico'}</span></Link>
      </nav>
    </SiteHeader>

    {preliminary && <div role="note" className="border-b-2 border-ink bg-warn">
      <p className="px-4 py-2 text-[15px] lg:px-6"><strong>Mapa preliminar: no está validado.</strong> No lo uses para decidir si una zona es segura. <a href="#fiabilidad" className="font-bold underline">Ver por qué</a></p>
    </div>}

    <main>
      <div className="lg:grid lg:grid-cols-[26rem_minmax(0,1fr)] lg:grid-rows-[auto_1fr]">
        <div className="px-4 pb-4 pt-5 lg:col-start-1 lg:row-start-1 lg:px-6">
          <h1 className="text-[30px] font-extrabold sm:text-[36px]">{published.loading ? 'Inundaciones en Esmeraldas' : map ? '¿Qué tan propensa a inundarse es tu zona?' : 'Capas geográficas de Esmeraldas'}</h1>
          {map && <>
            <p className="mt-2 text-muted">Acerca el mapa y toca tu calle, o usa tu ubicación.</p>
            <button type="button" className="btn-primary mt-3 w-full sm:w-auto" onClick={locate} disabled={locating || !reader}>{locating ? <span className="spinner" aria-hidden="true" /> : <LocateFixed size={20} aria-hidden="true" />}Usar mi ubicación</button>
            {locationError && <p role="alert" className="mt-2 text-[15px] font-bold text-mark-ink">{locationError}</p>}
          </>}
          {!published.loading && !map && !published.error && <p className="mt-2 text-muted">Todavía no hay un mapa de susceptibilidad publicado.</p>}
        </div>

        <div className="min-w-0 px-4 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:px-0">
          <div className="lg:sticky lg:top-0">
            <LayerMap layers={visible} className="map lg:!h-[100dvh] lg:!rounded-none lg:!border-y-0 lg:!border-r-0" label="Mapa público de susceptibilidad y capas publicadas" onPick={map ? setPoint : undefined} point={point} follow={point?.located ? point : null} />
          </div>
        </div>

        <div className="min-w-0 space-y-5 px-4 py-5 lg:col-start-1 lg:row-start-2 lg:px-6">
          {published.error && <Notice kind="error">{published.error}</Notice>}
          {preview.error && <Notice kind="error">{preview.error}</Notice>}
          {map && <>
            <PointReadout map={map} point={point} level={point && reader ? reader.read(point) : null} />
            <ClassFilter classes={map.classes} colors={map.colors} filter={filter} />
            <OpacityControl value={opacity} onChange={setOpacity} />
          </>}

          <section aria-labelledby="titulo-capas">
            <div className="flex items-center justify-between gap-2 border-b-2 border-ink"><h2 id="titulo-capas" className="py-2 text-lg font-extrabold">Capas publicadas</h2><RefreshButton onClick={() => { setGeometries({}); load(); published.load() }} loading={loading} /></div>
            {error && <div className="mt-3"><Notice kind="error">{error}</Notice></div>}
            {geometryError && <div className="mt-3"><Notice kind="error">{geometryError}</Notice></div>}
            {loading && !layers && <div className="mt-3"><ListSkeleton rows={2} /></div>}
            {layers?.length === 0 && <div className="mt-3"><Empty title="Todavía no hay capas publicadas">Cuando el equipo técnico publique una capa, aparecerá aquí.</Empty></div>}
            <ul>
              {layers?.map((l) => <li key={l.version_id} className="border-b border-line py-2.5">
                <label className="flex cursor-pointer items-start gap-3">
                  <input type="checkbox" className="mt-1 h-5 w-5 shrink-0" checked={isOn(l.version_id)} onChange={() => toggle(l.version_id)} />
                  <span className="min-w-0 flex-1">
                    <span className="block break-words font-bold">{l.layer_name}</span>
                    <span className="flex items-center gap-2 text-sm text-muted"><span aria-hidden="true" className="inline-block h-3 w-5 border-2" style={{ borderColor: LAYER_STYLE[l.category]?.color, background: `${LAYER_STYLE[l.category]?.fillColor || '#ffffff'}33` }} />{CATEGORIES[l.category]?.label} · versión {l.version_number}</span>
                  </span>
                </label>
                <details className="pl-8 text-sm">
                  <summary className="cursor-pointer py-1.5 font-bold text-plano">Fuente y condiciones de uso</summary>
                  <p className="break-words">{l.source_name}{l.source_organization ? ` · ${l.source_organization}` : ''}</p>
                  <p className="text-muted">Fecha de la fuente: {fmtDay(l.source_date)}</p>
                  <p className="mt-1 break-words text-muted">{l.license_terms}</p>
                  {/^https?:\/\//i.test(l.source_url || '') && <a className="mt-1 block break-all font-bold text-plano underline" href={l.source_url} target="_blank" rel="noreferrer">Abrir la fuente</a>}
                </details>
              </li>)}
            </ul>
          </section>

          <p className="flex gap-3 border-2 border-ink p-3.5"><Phone className="mt-1 shrink-0" size={20} aria-hidden="true" /><span>¿Hay una inundación ahora? Llama al <a href="tel:911" className="font-extrabold underline">ECU 911</a>. Este visor no emite alertas.</span></p>
        </div>
      </div>

      <section id="como-funciona" aria-labelledby="titulo-como" className="border-t-2 border-ink bg-wash">
        <div className="mx-auto max-w-4xl px-4 py-12">
          <h2 id="titulo-como" className="text-[26px] font-extrabold sm:text-[32px]">Cómo funciona</h2>
          <p className="mt-2 max-w-[65ch] text-muted">El sistema tiene seis módulos. Del 1 al 5 van en orden, del dato al mapa; el 6 controla quién puede hacer cada cosa.</p>
          <ol className="mt-7 border-t border-ink">
            {MODULES.map((module) => <li key={module.number} className="grid gap-x-5 gap-y-2 border-b border-ink py-5 sm:grid-cols-[3rem_minmax(0,1fr)]">
              <span aria-hidden="true" className="num grid h-10 w-10 place-items-center bg-ink text-lg font-extrabold text-white">{module.number}</span>
              <div>
                <h3 className="text-xl font-extrabold">{module.name}</h3>
                <p className="mt-1 max-w-[65ch]">{module.plain}</p>
                <p className="mt-1 max-w-[65ch] text-sm text-muted">{module.detail}</p>
              </div>
            </li>)}
          </ol>
        </div>
      </section>

      <section id="fiabilidad" aria-labelledby="titulo-fiabilidad" className="mx-auto max-w-4xl px-4 py-12">
        <h2 id="titulo-fiabilidad" className="text-[26px] font-extrabold sm:text-[32px]">Qué tan fiable es</h2>
        <div className="mt-3 max-w-[65ch] space-y-3">
          <p>El mapa compara unas zonas con otras: dice cuáles se parecen más a los lugares donde ya hubo inundaciones. <strong>No dice cuándo habrá una</strong>, ni la probabilidad real de que ocurra, y no usa datos de lluvia.</p>
          <p>Que tu zona tenga un nivel bajo <strong>no garantiza que no se inunde</strong>.</p>
          {map && <p>En pruebas con zonas que el modelo no había visto obtuvo un AUC-ROC de {fmtNumber(map.auc, 3)} (1 sería perfecto y 0,5 equivale a adivinar) y un error de Brier de {fmtNumber(map.brier, 3)} (0 sería perfecto).{preliminary && ' El proyecto exige al menos 0,92 y como máximo 0,10: por eso el mapa es preliminar.'}</p>}
        </div>
        {map && <details className="mt-5 border-t border-line pt-3">
          <summary className="cursor-pointer font-bold text-plano">Fuentes del modelo {map.number}, generado el {fmtDate(map.generated_at)}</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px]">{map.sources.map((s) => <li key={`${s.layer}-${s.source_date}`} className="break-words">{s.layer}: {s.source}{s.organization ? `, ${s.organization}` : ''} ({fmtDay(s.source_date)}). {s.license_terms}</li>)}</ul>
        </details>}
      </section>
    </main>

    <footer className="pb-safe bg-ink text-white">
      <div className="mx-auto max-w-4xl space-y-2 px-4 py-8 text-[15px]">
        <p>GeoFlood-AI · Proyecto académico sobre la ciudad de Esmeraldas, Ecuador. No es un mapa oficial.</p>
        {API_URL && <p>Para programas SIG como QGIS: <a className="font-bold underline" href={`${API_URL}/ogc/wms?service=WMS&request=GetCapabilities`} target="_blank" rel="noreferrer">WMS (imágenes)</a> · <a className="font-bold underline" href={`${API_URL}/ogc/wfs?service=WFS&request=GetCapabilities`} target="_blank" rel="noreferrer">WFS (entidades)</a></p>}
      </div>
    </footer>
  </div>
}
