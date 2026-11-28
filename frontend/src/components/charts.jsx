// Gráficos del módulo 4. Son listas con texto: cada valor se lee sin depender del color ni del puntero.

// Par divergente: cálido sube la susceptibilidad, frío la baja; el cero es la línea central.
export const RAISES = '#ec4647'
export const LOWERS = '#257de0'

const signed = (value) => `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value).toLocaleString('es-EC', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

/** Magnitud: una sola serie, una barra por fila, de mayor a menor. Color neutro: no indica sentido. */
export function Bars({ rows, label }) {
  const max = Math.max(...rows.map((row) => row.value), 0) || 1
  return <ul aria-label={label} className="space-y-3">
    {rows.map((row) => <li key={row.id}>
      <p className="flex items-baseline justify-between gap-3"><span className="min-w-0 break-words font-semibold">{row.label}</span><span className="num shrink-0">{row.text}</span></p>
      <div aria-hidden="true" className="mt-1 h-3"><div className="h-full rounded-r bg-plano" style={{ width: `${Math.max(100 * row.value / max, 0.5)}%` }} /></div>
    </li>)}
  </ul>
}

/** Polaridad: barras hacia la derecha (sube) o la izquierda (baja) desde cero. */
export function DivergingBars({ rows, label }) {
  const max = Math.max(...rows.map((row) => Math.abs(row.value)), 0) || 1
  return <div>
    <p className="mb-3 flex flex-wrap justify-between gap-x-4 gap-y-1 text-sm">
      <span className="inline-flex items-center gap-2"><span aria-hidden="true" className="h-3 w-5 rounded-sm" style={{ background: LOWERS }} />← Baja la susceptibilidad (−)</span>
      <span className="inline-flex items-center gap-2">(+) Sube la susceptibilidad →<span aria-hidden="true" className="h-3 w-5 rounded-sm" style={{ background: RAISES }} /></span>
    </p>
    <ul aria-label={label} className="space-y-3">
      {rows.map((row) => {
        const width = `${50 * Math.abs(row.value) / max}%`
        return <li key={row.id}>
          <p className="flex items-baseline justify-between gap-3"><span className="min-w-0 break-words"><span className="font-semibold">{row.label}</span>{row.detail && <span className="num text-sm text-muted"> · {row.detail}</span>}</span><span className="num shrink-0">{signed(row.value)}</span></p>
          <div aria-hidden="true" className="relative mt-1 h-3">
            <div className="absolute inset-y-[-3px] left-1/2 w-px bg-muted" />
            {row.value >= 0
              ? <div className="absolute inset-y-0 left-1/2 rounded-r" style={{ width, background: RAISES }} />
              : <div className="absolute inset-y-0 right-1/2 rounded-l" style={{ width, background: LOWERS }} />}
          </div>
        </li>
      })}
    </ul>
  </div>
}
