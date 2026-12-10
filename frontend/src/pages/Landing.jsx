// Portada para la ciudadanía: de «mi barrio» al mapa en un toque.
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Check, ChevronDown, LocateFixed, LogIn, MousePointerClick, Phone, ScanSearch, Smartphone } from 'lucide-react'
import { MEANING } from '../components/PointReadout'
import { Brand, MODULE_ICONS, headerLink } from '../components/Shell'
import { useLoad } from '../components/ui'
import { fmtNumber } from '../lib/labels'
import { MODULES } from '../lib/modules'
import { supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const NAMES = ['Muy baja', 'Baja', 'Media', 'Alta', 'Muy alta']
const COLORS = ['#86b6ef', '#5598e7', '#2a78d6', '#1c5cab', '#0d366b']

const STEPS = [
  [Smartphone, 'Abre el mapa', 'Funciona en cualquier teléfono. No pide cuenta ni instalar nada.'],
  [MousePointerClick, 'Busca tu calle', 'Usa tu ubicación o toca el punto. Tu ubicación no se guarda ni se envía.'],
  [ScanSearch, 'Lee el nivel', 'Del 1 al 5, con una frase que dice qué significa.']
]

const title = 'text-[28px] font-extrabold leading-tight sm:text-[40px]'
const wrap = 'mx-auto max-w-6xl px-4 sm:px-6'

function Question({ q, children }) {
  return <details className="group border-b border-line">
    <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-3 text-lg font-bold [&::-webkit-details-marker]:hidden">{q}<ChevronDown size={22} className="shrink-0 text-plano transition-transform group-open:rotate-180" aria-hidden="true" /></summary>
    <p className="max-w-[62ch] pb-5">{children}</p>
  </details>
}

export default function Landing() {
  const { session } = useAuth()
  const { data: map } = useLoad(() => unwrap(supabase.rpc('published_map')), [])
  const colors = map?.colors || COLORS

  // En el teléfono, la acción principal acompaña cuando los botones de arriba ya no se ven.
  const actions = useRef(null)
  const [away, setAway] = useState(false)
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => setAway(!entry.isIntersecting && entry.boundingClientRect.top < 0))
    observer.observe(actions.current)
    return () => observer.disconnect()
  }, [])

  return <div className="min-h-[100dvh] bg-white">
    <header className="pt-safe sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur">
      <div className={`${wrap} flex h-16 items-center justify-between gap-3`}>
        <Link to="/" aria-label="GeoFlood Esmeraldas, inicio"><Brand /></Link>
        <nav aria-label="Principal" className="flex items-center gap-1">
          <a href="#niveles" className={`${headerLink} max-md:hidden`}>Niveles</a>
          <a href="#preguntas" className={`${headerLink} max-md:hidden`}>Preguntas</a>
          <a href="#como-funciona" className={`${headerLink} max-md:hidden`}>Cómo se hizo</a>
          <Link to={session ? '/tecnico' : '/acceso'} className={headerLink}><LogIn size={18} aria-hidden="true" /><span className="max-sm:sr-only">{session ? 'Panel técnico' : 'Acceso técnico'}</span></Link>
          <Link to="/mapa" className="btn-primary !min-h-11">Ver el mapa</Link>
        </nav>
      </div>
    </header>

    <main>
      <section aria-labelledby="titulo-portada" className="bg-gradient-to-b from-wash to-white">
        <div className={`${wrap} grid items-center gap-10 py-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:py-16`}>
          <div className="rise">
            <h1 id="titulo-portada" className="text-[36px] font-extrabold leading-[1.05] sm:text-[56px]">¿Qué tan propenso a inundarse es <span className="text-plano">tu barrio?</span></h1>
            <p className="mt-5 max-w-[46ch] text-lg text-muted sm:text-xl">El mapa de la ciudad de Esmeraldas, calle por calle, en cinco niveles.</p>
            <div ref={actions} className="mt-7 flex flex-col gap-3 sm:flex-row">
              <Link to="/mapa?ubicacion=1" className="btn-primary !min-h-14 text-lg"><LocateFixed size={22} aria-hidden="true" />Usar mi ubicación</Link>
              <Link to="/mapa" className="btn-secondary !min-h-14 text-lg">Explorar el mapa<ArrowRight size={20} aria-hidden="true" /></Link>
            </div>
            <ul className="mt-6 space-y-1.5 text-[15px] text-muted">
              {['Gratis y sin cuenta', 'Cuadros de 12,5 metros', 'Se ve en el teléfono'].map((fact) => <li key={fact} className="flex items-center gap-1.5"><Check size={18} className="text-plano" aria-hidden="true" />{fact}</li>)}
            </ul>
          </div>
          <figure className="relative">
            <img src="/img/carta.jpg" width="1800" height="1800" fetchPriority="high" alt="Mapa de la ciudad de Esmeraldas entre el océano Pacífico, el río Esmeraldas y el río Teaone, con las zonas urbanas en cinco tonos de azul según su susceptibilidad a inundarse." className="aspect-square w-full rounded-3xl object-cover shadow-elevada sm:aspect-[5/4] lg:aspect-square" />
            <figcaption className="absolute inset-x-3 bottom-3 rounded-2xl bg-white/95 p-3 shadow-suave sm:inset-x-auto sm:right-4 sm:w-72">
              <span className="flex h-2.5 overflow-hidden rounded-full" aria-hidden="true">{colors.map((color) => <span key={color} className="flex-1" style={{ background: color }} />)}</span>
              <span className="mt-1.5 flex justify-between text-sm font-bold"><span>Muy baja</span><span>Muy alta</span></span>
              <span className="block text-sm text-muted">Susceptibilidad a inundarse</span>
            </figcaption>
          </figure>
        </div>
      </section>

      <section id="niveles" aria-labelledby="titulo-niveles" className="scroll-mt-16">
        <div className={`${wrap} py-14 sm:py-20`}>
          <h2 id="titulo-niveles" className={title}>Cómo leer los cinco niveles</h2>
          <p className="mt-3 max-w-[60ch] text-muted">Mientras más oscuro el azul, más se parece ese lugar a los sitios donde ya se han registrado inundaciones.</p>
          <ol className="mt-9 grid gap-x-2 gap-y-5 md:grid-cols-5">
            {NAMES.map((name, i) => <li key={name} className="grid grid-cols-[3.5rem_minmax(0,1fr)] gap-4 md:block">
              <span aria-hidden="true" className="block rounded-xl md:h-16" style={{ background: colors[i] }} />
              <div>
                <h3 className="text-xl font-extrabold md:mt-4">{name}</h3>
                <p className="text-sm font-bold text-plano">Nivel {i + 1} de 5</p>
                <p className="mt-1.5 text-[15px] text-muted">{MEANING[i]}</p>
              </div>
            </li>)}
          </ol>
        </div>
      </section>

      <section aria-labelledby="titulo-pasos" className="bg-wash">
        <div className={`${wrap} grid gap-10 py-14 sm:py-20 lg:grid-cols-2 lg:items-center`}>
          <div>
            <h2 id="titulo-pasos" className={title}>Encuentra tu calle en tres pasos</h2>
            <ol className="mt-8 space-y-6">
              {STEPS.map(([Icon, name, detail], i) => <li key={name} className="flex gap-4">
                <span aria-hidden="true" className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-white text-plano shadow-suave"><Icon size={23} /></span>
                <div><h3 className="text-xl font-extrabold">{i + 1}. {name}</h3><p className="mt-1 max-w-[44ch] text-muted">{detail}</p></div>
              </li>)}
            </ol>
          </div>
          <figure>
            <img src="/img/puerto-960.jpg" srcSet="/img/puerto-960.jpg 960w, /img/puerto-1920.jpg 1920w" sizes="(min-width: 1024px) 560px, 100vw" width="1920" height="1014" loading="lazy" alt="Lanchas amarradas en el puerto pesquero artesanal de Esmeraldas." className="aspect-[4/3] w-full rounded-3xl object-cover shadow-elevada" />
            <figcaption className="mt-2 text-sm text-muted">Puerto pesquero artesanal. Foto: Agencia de Noticias ANDES, CC BY-SA 2.0.</figcaption>
          </figure>
        </div>
      </section>

      <section aria-labelledby="titulo-ciudad" className="relative isolate">
        <img src="/img/atardecer-1920.jpg" srcSet="/img/atardecer-960.jpg 960w, /img/atardecer-1920.jpg 1920w" sizes="100vw" width="1920" height="1080" loading="lazy" alt="Atardecer en la playa de Las Palmas, Esmeraldas." className="absolute inset-0 -z-10 h-full w-full object-cover object-[50%_85%]" />
        <div className="bg-gradient-to-t from-ink/95 via-ink/40 to-transparent">
          <div className={`${wrap} flex min-h-[70dvh] flex-col justify-end py-10 text-white sm:py-14`}>
            <h2 id="titulo-ciudad" className={title}>Una ciudad entre el mar y dos ríos</h2>
            <p className="mt-3 max-w-[56ch] text-lg">Esmeraldas está entre el océano Pacífico, el río Esmeraldas y el río Teaone. Este proyecto compara unas calles con otras para saber dónde mirar primero.</p>
            <p className="mt-5 text-sm text-white/75">Playa Las Palmas. Foto: Andrés Medina, CC0.</p>
          </div>
        </div>
      </section>

      <section id="preguntas" aria-labelledby="titulo-preguntas" className="scroll-mt-16">
        <div className={`${wrap} grid gap-10 py-14 sm:py-20 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]`}>
          <div>
            <h2 id="titulo-preguntas" className={title}>Antes de usar el mapa</h2>
            <div className="mt-6 border-t border-line">
              <Question q="¿Avisa cuándo habrá una inundación?">No. No usa datos de lluvia ni emite alertas. Muestra qué zonas son más propensas, comparadas entre sí.</Question>
              <Question q="Si mi zona sale baja, ¿estoy a salvo?">No necesariamente. Un nivel bajo no garantiza que no se inunde.</Question>
              <Question q="¿Qué tan fiable es?">Es una primera orientación y todavía no está validado.{map?.auc != null && map.accepted !== true && ` Su acierto (AUC-ROC ${fmtNumber(map.auc, 2)}, Brier ${fmtNumber(map.brier, 2)}) no llega a la meta del proyecto (0,92 y 0,10).`}</Question>
              <Question q="¿Es un mapa oficial?">No. Es un proyecto académico sobre la ciudad de Esmeraldas.</Question>
            </div>
          </div>
          <a href="tel:911" className="block self-start rounded-3xl bg-mark-50 p-7 text-mark-ink transition-shadow hover:shadow-elevada">
            <span aria-hidden="true" className="grid h-12 w-12 place-items-center rounded-2xl bg-mark text-white"><Phone size={24} /></span>
            <span className="mt-5 block text-lg font-bold">¿Hay una inundación ahora?</span>
            <span className="block text-[40px] font-extrabold leading-tight">Llama al ECU 911</span>
          </a>
        </div>
      </section>

      <section id="como-funciona" aria-labelledby="titulo-como" className="scroll-mt-16 bg-ink text-white">
        <div className={`${wrap} py-14 sm:py-20`}>
          <h2 id="titulo-como" className={title}>Cómo se hizo</h2>
          <p className="mt-3 max-w-[60ch] text-white/75">El sistema tiene seis módulos. Del 1 al 5 van en orden, del dato al mapa; el 6 controla quién puede hacer cada cosa.</p>
          <ol className="mt-10 grid gap-x-12 md:grid-cols-2">
            {MODULES.map((module, i) => { const Icon = MODULE_ICONS[i]; return <li key={module.number} className="flex gap-4 border-t border-white/15 py-6">
              <span aria-hidden="true" className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-white/10 text-menta"><Icon size={22} /></span>
              <div>
                <h3 className="text-xl font-extrabold">{module.number}. {module.name}</h3>
                <p className="mt-1">{module.plain}</p>
                <p className="mt-1 text-sm text-white/65">{module.detail}</p>
              </div>
            </li> })}
          </ol>
        </div>
      </section>

      <section aria-labelledby="titulo-final" className="bg-plano text-white">
        <div className={`${wrap} flex flex-wrap items-center justify-between gap-5 py-12`}>
          <h2 id="titulo-final" className="text-[28px] font-extrabold leading-tight sm:text-[34px]">Revisa tu barrio ahora</h2>
          <Link to="/mapa" className="btn !min-h-14 bg-white text-lg text-ink hover:bg-wash">Abrir el mapa<ArrowRight size={20} aria-hidden="true" /></Link>
        </div>
      </section>
    </main>

    <footer className="pb-safe bg-ink text-white">
      <div className={`${wrap} space-y-2 py-9 text-[15px] ${away ? 'max-md:pb-24' : ''}`}>
        <p>GeoFlood-AI · Proyecto académico sobre la ciudad de Esmeraldas, Ecuador.</p>
        <p className="text-white/70">Mapa de la portada con calles, ríos y costa © colaboradores de <a className="underline" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> (ODbL). Fotos: <a className="underline" href="https://commons.wikimedia.org/" target="_blank" rel="noreferrer">Wikimedia Commons</a>.</p>
      </div>
    </footer>

    {away && <div className="pb-safe rise fixed inset-x-0 bottom-0 z-30 border-t border-line bg-white/95 backdrop-blur md:hidden">
      <div className="px-4 py-3"><Link to="/mapa?ubicacion=1" className="btn-primary w-full"><LocateFixed size={20} aria-hidden="true" />Usar mi ubicación</Link></div>
    </div>}
  </div>
}
