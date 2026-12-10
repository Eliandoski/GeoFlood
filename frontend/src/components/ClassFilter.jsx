// Leyenda de cinco clases que además filtra el mapa (RF-011, RIE-UI-001).
import { useEffect, useState } from 'react'
import { filteredImage, visibleImage } from '../lib/classImage'
import { fmtNumber } from '../lib/labels'

/** Estado del filtro y dirección de la imagen que debe mostrar el mapa. */
export function useClassFilter(url, colors) {
  const [hidden, setHidden] = useState(() => new Set())
  const [filtered, setFiltered] = useState(null)
  const key = [...hidden].sort().join('')
  useEffect(() => {
    if (!url || !colors || !key) return
    let alive = true
    filteredImage(url, colors, hidden)
      .then((result) => alive && setFiltered({ url, key, result }))
      .catch((e) => console.error(e))
    return () => { alive = false }
  }, [url, key]) // eslint-disable-line react-hooks/exhaustive-deps
  const toggle = (number) => setHidden((current) => { const next = new Set(current); next.has(number) ? next.delete(number) : next.add(number); return next })
  return { hidden, toggle, image: visibleImage(url, key, filtered) }
}

export function ClassFilter({ classes, colors, filter }) {
  return <fieldset className="min-w-0">
    <legend className="sr-only">Clases visibles en el mapa</legend>
    <p aria-hidden="true" className="border-b-2 border-ink py-2 text-lg font-extrabold">Susceptibilidad · cinco clases</p>
    <p className="py-1.5 text-sm text-muted">Desmarca un nivel para ocultarlo del mapa.</p>
    <ul className="space-y-1">
      {classes.map((row, i) => <li key={row.class}>
        <label className="flex cursor-pointer items-center gap-3 py-1.5">
          <input type="checkbox" className="h-5 w-5 shrink-0" checked={!filter.hidden.has(row.class)} onChange={() => filter.toggle(row.class)} />
          <span aria-hidden="true" className="h-4 w-6 shrink-0 rounded-sm" style={{ background: colors[i] }} />
          <span className="min-w-0 flex-1"><span className="font-semibold">{row.class}. {row.name}</span> <span className="num text-sm text-muted">{fmtNumber(row.area_km2, 2)} km² · {fmtNumber(row.pct, 1)} %</span></span>
        </label>
      </li>)}
    </ul>
  </fieldset>
}
