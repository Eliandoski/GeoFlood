// Módulo 4: clases, importancia de las variables y explicación de un punto (SHAP).
import { useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { Bars, DivergingBars } from './charts'
import { Field, Notice } from './ui'
import { fmtNumber } from '../lib/labels'

const value = (number) => fmtNumber(number, Math.abs(number) < 10 ? 2 : 0)

export function ClassLegend({ map }) {
  return <section className="card min-w-0">
    <div className="table-wrapper" role="region" aria-labelledby="tabla-clases" tabIndex={0}>
      <table className="data-table">
        <caption id="tabla-clases">Cinco clases por rupturas naturales (Jenks)</caption>
        <thead><tr><th scope="col">Clase</th><th scope="col">Probabilidad relativa</th><th scope="col">Superficie</th><th scope="col">Del área evaluada</th></tr></thead>
        <tbody>{map.classes.map((row, i) => <tr key={row.class}>
          <th scope="row"><span aria-hidden="true" className="mr-2 inline-block h-3 w-5 rounded-sm align-middle" style={{ background: map.scale.colors[i] }} />{row.class}. {row.name}</th>
          <td className="num" data-label="Probabilidad relativa">{i === 0 ? 'de ' : 'más de '}{fmtNumber(row.from, 3)} a {fmtNumber(row.to, 3)}</td>
          <td className="num" data-label="Superficie">{fmtNumber(row.area_km2, 2)} km²</td>
          <td className="num" data-label="Del área evaluada">{fmtNumber(row.pct, 1)} %</td>
        </tr>)}</tbody>
      </table>
    </div>
    <p className="mt-2 text-sm text-muted">Ajuste de los cortes (GVF): <span className="num">{fmtNumber(map.stats.gvf, 3)}</span>. Los cortes son propios de este modelo.</p>
  </section>
}

export function Importance({ shap, variables }) {
  const described = Object.fromEntries(variables.map((v) => [v.code, v]))
  const ordered = [...shap].sort((a, b) => b.mean_abs - a.mean_abs)
  const [code, setCode] = useState('')
  const chosen = ordered.find((item) => item.code === code) || ordered[0]
  const unit = described[chosen.code]?.unit
  return <>
    <section className="card min-w-0">
      <h2 className="text-lg font-bold">Qué pesa en el modelo (SHAP)</h2>
      <p className="mb-4 mt-1 text-sm text-muted">Contribución media de cada variable a la puntuación, en cualquier sentido. El porcentaje es su parte del total.</p>
      <Bars label="Importancia de las variables" rows={ordered.map((item) => ({ id: item.code, label: described[item.code]?.name || item.code, value: item.mean_abs, text: `${fmtNumber(100 * item.share, 1)} %` }))} />
      <p className="mt-4 text-sm text-muted">Explica cómo decide el modelo; no demuestra causas. Una variable puede pesar porque refleja dónde se reportan los eventos (por ejemplo, cerca de las vías).</p>
    </section>
    <section className="card min-w-0 space-y-4">
      <Field id="variable-shap" label="Efecto según el valor de la variable" as="select" value={chosen.code} onChange={(e) => setCode(e.target.value)} hint="Cada fila reúne un grupo de celdas y muestra su contribución media.">
        {ordered.map((item) => <option key={item.code} value={item.code}>{described[item.code]?.name || item.code}</option>)}
      </Field>
      <DivergingBars label={`Efecto de ${described[chosen.code]?.name}`} rows={chosen.dependence.map((group, i) => ({ id: i, label: group.from === group.to ? value(group.from) : `${value(group.from)} a ${value(group.to)}`, detail: `${unit && unit !== 'índice' && unit !== 'adimensional' ? `${unit} · ` : ''}${fmtNumber(group.cells, 0)} celdas`, value: group.contribution }))} />
    </section>
  </>
}

export function PointExplanation({ point, state, onAsk }) {
  const [typed, setTyped] = useState(null)
  // Un punto nuevo (por ejemplo, tocado en el mapa) sustituye lo escrito a medias.
  useEffect(() => { setTyped(null) }, [point])
  const fields = typed || { latitude: point ? point.latitude.toFixed(5) : '', longitude: point ? point.longitude.toFixed(5) : '' }
  const change = (key) => (event) => setTyped({ ...fields, [key]: event.target.value })
  const submit = (event) => {
    event.preventDefault()
    onAsk({ latitude: Number(fields.latitude), longitude: Number(fields.longitude) })
  }
  const answer = state.answer
  return <section className="card min-w-0 space-y-4">
    <div><h2 className="text-lg font-bold">Explicar un punto</h2><p className="mt-1 text-sm text-muted">Toca el mapa o escribe las coordenadas.</p></div>
    <form onSubmit={submit} className="grid items-start gap-3 sm:grid-cols-[1fr_1fr_auto]">
      <Field id="latitude" label="Latitud" type="number" inputMode="decimal" step="any" min={-90} max={90} required value={fields.latitude} onChange={change('latitude')} placeholder="0.96" error="Escribe la latitud." />
      <Field id="longitude" label="Longitud" type="number" inputMode="text" step="any" min={-180} max={180} required value={fields.longitude} onChange={change('longitude')} placeholder="-79.65" error="Escribe la longitud." />
      <button type="submit" className="btn-secondary sm:mt-7" disabled={state.loading}>{state.loading ? <span className="spinner" aria-hidden="true" /> : <Search size={18} aria-hidden="true" />}Consultar</button>
    </form>
    <div aria-live="polite" className="space-y-4">
      {state.loading && <p className="text-sm text-muted">Consultando… la primera vez el servidor descarga el archivo y puede tardar.</p>}
      {state.error && <Notice kind="warn">{state.error}</Notice>}
      {answer && <>
        <p><span className="font-bold">Clase {answer.class}: {answer.class_name}.</span> Probabilidad relativa <span className="num">{fmtNumber(answer.probability, 3)}</span> en <span className="num">{fmtNumber(answer.latitude, 5)}, {fmtNumber(answer.longitude, 5)}</span>.</p>
        <DivergingBars label="Contribución de cada variable en este punto" rows={answer.contributions.map((item) => ({ id: item.code, label: item.name, detail: `${value(item.value)}${item.unit && item.unit !== 'índice' && item.unit !== 'adimensional' ? ` ${item.unit}` : ''}`, value: item.contribution }))} />
        <p className="text-sm text-muted">Puntuación (log-odds): base <span className="num">{fmtNumber(answer.base, 3)}</span> más las contribuciones = <span className="num">{fmtNumber(answer.score, 3)}</span>. La probabilidad promedia varios modelos, así que no sale exactamente de esa suma.</p>
      </>}
    </div>
  </section>
}
