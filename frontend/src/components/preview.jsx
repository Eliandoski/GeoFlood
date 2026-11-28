// Mapas ráster del panel: imagen privada, leyenda de la escala y descarga firmada.
import { useEffect, useState } from 'react'
import { legendTicks } from '../lib/variables'
import { supabase } from '../lib/supabase'

// La imagen se descarga con la sesión (el bucket es privado) y se muestra desde memoria.
export function usePreview(item) {
  const [state, setState] = useState({})
  const path = item?.preview_path
  useEffect(() => {
    if (!path) return
    let alive = true
    let url
    supabase.storage.from(item.bucket).download(path).then(({ data, error }) => {
      if (!alive) return
      if (error) { console.error(error); setState({ path, error: 'No se pudo cargar la imagen del mapa.' }); return }
      url = URL.createObjectURL(data)
      setState({ path, url })
    })
    return () => { alive = false; if (url) URL.revokeObjectURL(url) }
  }, [path]) // eslint-disable-line react-hooks/exhaustive-deps
  return state.path === path ? state : {}
}

export function Legend({ name, unit, scale }) {
  return <figure className="card" aria-label={`Escala de ${name}`}>
    <figcaption className="mb-2 font-bold">{name} <span className="font-normal text-muted">({unit})</span></figcaption>
    <div className="h-4 rounded-full border border-line" style={{ background: `linear-gradient(90deg, ${scale.colors.join(', ')})` }} />
    <div className="num mt-1 flex justify-between text-[13px]">{legendTicks(scale).map((tick, i) => <span key={i}>{tick}</span>)}</div>
    <p className="mt-2 text-sm text-muted">Más oscuro = valor mayor.{scale.clipped_above && ' Los valores por encima del percentil 98 comparten el tono más oscuro.'}{scale.clipped_below && ' Los inferiores al percentil 2, el más claro.'}</p>
  </figure>
}

export function OpacityControl({ value, onChange }) {
  return <div className="card flex flex-wrap items-center gap-3">
    <label htmlFor="opacidad" className="font-semibold">Opacidad</label>
    <input id="opacidad" type="range" min="0.2" max="1" step="0.05" className="min-w-0 flex-1" value={value} onChange={(e) => onChange(Number(e.target.value))} />
    <span className="num text-sm text-muted">{Math.round(value * 100)} %</span>
  </div>
}

/** Descarga con enlace firmado de un minuto. Devuelve un mensaje si falla. */
export async function downloadObject(item) {
  const { data, error } = await supabase.storage.from(item.bucket).createSignedUrl(item.object_path, 60, { download: true })
  if (error) { console.error(error); return 'No se pudo preparar la descarga.' }
  window.location.assign(data.signedUrl)
  return ''
}
