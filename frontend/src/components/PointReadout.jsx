// Lectura del punto elegido: nivel, escala de cinco pasos y qué significa.
import { fmtNumber } from '../lib/labels'

export const MEANING = [
  'Se parece poco a los lugares donde se han registrado inundaciones. Aun así puede inundarse.',
  'Se parece algo menos que otras zonas a los lugares con inundaciones registradas.',
  'Tiene un parecido intermedio con los lugares donde se han registrado inundaciones.',
  'Se parece bastante a los lugares donde se han registrado inundaciones.',
  'Es de las zonas que más se parecen a los lugares donde se han registrado inundaciones.'
]

export default function PointReadout({ map, point, level }) {
  const row = level ? map.classes.find((c) => c.class === level) : null
  return <section aria-live="polite" aria-label="Nivel del punto elegido" className="panel overflow-hidden">
    {!point && <p className="p-4 text-muted">Todavía no has elegido un punto.</p>}
    {point && !row && <div className="p-4">
      <p className="text-lg font-extrabold">Sin dato en ese punto</p>
      <p className="mt-1">Está fuera de la zona urbana analizada o sobre el agua. Prueba a tocar otra calle.</p>
    </div>}
    {point && row && <>
      <div className="p-4">
        <p>{point.located ? 'Donde estás' : 'En el punto que tocaste'}, la susceptibilidad es:</p>
        <p className="text-[32px] font-extrabold leading-tight">{row.name} <span className="text-lg font-bold text-muted">nivel {level} de 5</span></p>
        <ol className="mt-3 flex gap-1" aria-hidden="true">
          {map.colors.map((color, i) => <li key={color} className={`h-5 flex-1 rounded ${i + 1 === level ? 'outline outline-[3px] outline-offset-1 outline-ink' : ''}`} style={{ background: color }} />)}
        </ol>
        <p className="mt-3">{MEANING[level - 1]}</p>
      </div>
      <p className="border-t border-line bg-wash px-4 py-2.5 text-sm">{map.accepted !== true && 'Dato preliminar. '}Punto {fmtNumber(point.latitude, 5)}; {fmtNumber(point.longitude, 5)}.</p>
    </>}
  </section>
}
