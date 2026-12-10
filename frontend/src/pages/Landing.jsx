// Portada para la ciudadanía: la carta real de la ciudad y el camino directo a «mi barrio».
import { Link } from 'react-router-dom'
import { ArrowRight, LocateFixed, LogIn, Phone } from 'lucide-react'
import { MEANING } from '../components/PointReadout'
import { SiteHeader, headerLink } from '../components/Shell'
import { useLoad } from '../components/ui'
import { fmtNumber } from '../lib/labels'
import { MODULES } from '../lib/modules'
import { supabase, unwrap } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

const NAMES = ['Muy baja', 'Baja', 'Media', 'Alta', 'Muy alta']
const COLORS = ['#86b6ef', '#5598e7', '#2a78d6', '#1c5cab', '#0d366b']

const STEPS = [
  ['Abre el mapa', 'No pide cuenta ni instalar nada.'],
  ['Busca tu calle', 'Usa tu ubicación o toca el punto. Tu ubicación no se guarda ni se envía.'],
  ['Lee el nivel', 'Del 1 al 5, con una frase que dice qué significa.']
]

const title = 'text-[30px] font-extrabold leading-[1.05] sm:text-[44px]'

function Credit({ children }) {
  return <figcaption className="mt-2 text-sm">{children}</figcaption>
}

export default function Landing() {
  const { session } = useAuth()
  const { data: map } = useLoad(() => unwrap(supabase.rpc('published_map')), [])
  // Mientras no conste que está aceptado, se presenta como preliminar.
  const preliminary = map?.accepted !== true
  const colors = map?.colors || COLORS

  return <div className="min-h-[100dvh]">
    <SiteHeader>
      <nav aria-label="Principal" className="flex items-center gap-1">
        <Link to="/mapa" className={headerLink}>Ver el mapa</Link>
        <Link to={session ? '/tecnico' : '/acceso'} className={headerLink}><LogIn size={18} aria-hidden="true" /><span className="max-sm:sr-only">{session ? 'Panel técnico' : 'Acceso técnico'}</span></Link>
      </nav>
    </SiteHeader>

    <main>
      <section aria-labelledby="titulo-portada" className="relative flex flex-col bg-tierra lg:block lg:h-[calc(100dvh-3.5rem)] lg:min-h-[640px]">
        <div className="h-[36dvh] min-h-[240px] overflow-hidden lg:absolute lg:inset-0 lg:h-auto">
          <picture>
            <source media="(min-width: 1024px)" srcSet="/img/carta-ancha.jpg" width="2400" height="1300" />
            <img src="/img/carta.jpg" width="1800" height="1800" fetchPriority="high" alt="Carta de la ciudad de Esmeraldas entre el océano Pacífico, el río Esmeraldas y el río Teaone, con las zonas urbanas coloreadas en cinco tonos de azul según su susceptibilidad a inundarse." className="asentar h-full w-full object-cover object-[50%_55%] lg:object-left" />
          </picture>
        </div>
        <div className="relative -mt-10 px-3 pb-6 lg:absolute lg:inset-y-0 lg:right-0 lg:mt-0 lg:flex lg:w-[40rem] lg:max-w-[52%] lg:items-center lg:p-10">
          <div className="cartela rise p-5 sm:p-8">
            <h1 id="titulo-portada" className="text-[31px] font-extrabold leading-[1.02] sm:text-[52px] xl:text-[60px]">¿Qué tan propenso a inundarse es tu barrio?</h1>
            <p className="mt-4 text-lg sm:text-xl">El mapa de la ciudad de Esmeraldas, calle por calle, en cinco niveles. Gratis y sin cuenta.</p>
            <div className="mt-5 flex flex-col gap-3 sm:flex-row">
              <Link to="/mapa?ubicacion=1" className="btn-primary text-lg"><LocateFixed size={22} aria-hidden="true" />Usar mi ubicación</Link>
              <Link to="/mapa" className="btn-secondary text-lg">Ver el mapa<ArrowRight size={20} aria-hidden="true" /></Link>
            </div>
            {preliminary && <p className="mt-4 border-2 border-ink bg-tierra px-3 py-2 text-[15px]"><strong>Mapa preliminar: no está validado.</strong> No lo uses para decidir si una zona es segura.</p>}
          </div>
        </div>
      </section>

      <section aria-labelledby="titulo-niveles" className="bg-ink text-white">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:py-20 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)] lg:gap-14">
          <div>
            <h2 id="titulo-niveles" className={title}>Cinco tonos, como las profundidades de una carta</h2>
            <p className="mt-4 max-w-[46ch] text-agua">Mientras más oscuro, más se parece ese lugar a los sitios donde ya se han registrado inundaciones.</p>
          </div>
          <ol className="mt-8 lg:mt-0">
            {NAMES.map((name, i) => <li key={name} className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-stretch gap-4 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-6">
              <span aria-hidden="true" style={{ background: colors[i] }} />
              <div className="border-b border-white/20 py-4">
                <h3 className="text-2xl font-extrabold">{name} <span className="text-base font-normal text-agua">nivel {i + 1}</span></h3>
                <p className="mt-1 max-w-[52ch]">{MEANING[i]}</p>
              </div>
            </li>)}
          </ol>
        </div>
      </section>

      <section aria-labelledby="titulo-pasos" className="bg-agua">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:py-20">
          <h2 id="titulo-pasos" className={title}>Encuentra tu calle</h2>
          <ol className="mt-9 grid gap-8 md:grid-cols-3 md:gap-0">
            {STEPS.map(([name, detail], i) => <li key={name} className="md:pr-8">
              <div className="flex items-center"><span className="num grid h-14 w-14 shrink-0 place-items-center rounded-full bg-ink text-2xl font-extrabold text-white">{i + 1}</span>{i < 2 && <span aria-hidden="true" className="hidden h-0 flex-1 border-t-[3px] border-dashed border-ink md:-mr-8 md:block" />}</div>
              <h3 className="mt-4 text-2xl font-extrabold">{name}</h3>
              <p className="mt-1 max-w-[36ch]">{detail}</p>
            </li>)}
          </ol>
          <Link to="/mapa" className="btn-primary mt-10 text-lg">Buscar mi calle<ArrowRight size={20} aria-hidden="true" /></Link>
        </div>
      </section>

      <section aria-labelledby="titulo-ciudad" className="bg-ink text-white">
        <figure>
          <img src="/img/ciudad-noche.jpg" width="1280" height="610" loading="lazy" alt="Vista nocturna de la ciudad de Esmeraldas, con las luces de las casas subiendo por los cerros." className="h-[38dvh] min-h-[240px] w-full object-cover object-bottom sm:h-[64dvh]" />
          <figcaption className="px-4 pt-2 text-sm text-agua">Esmeraldas de noche. Foto: KelvinLemos, CC BY-SA 4.0.</figcaption>
        </figure>
        <div className="mx-auto max-w-6xl px-4 pb-14 pt-10 sm:pb-20 lg:grid lg:grid-cols-2 lg:items-center lg:gap-14">
          <div>
            <h2 id="titulo-ciudad" className={title}>Una ciudad entre el mar y dos ríos</h2>
            <p className="mt-4 max-w-[52ch] text-lg">Esmeraldas está entre el océano Pacífico, el río Esmeraldas y el río Teaone. Este proyecto mira la zona urbana en cuadros de 12,5 metros para comparar unas calles con otras.</p>
          </div>
          <figure className="mt-8 lg:mt-0">
            <img src="/img/malecon.jpg" width="1280" height="853" loading="lazy" alt="Malecón de la playa de Las Palmas, con los cerros verdes detrás." className="w-full" />
            <Credit><span className="text-agua">Malecón de Las Palmas. Foto: Afrox, CC BY-SA 4.0.</span></Credit>
          </figure>
        </div>
      </section>

      <section aria-labelledby="titulo-limites" className="bg-tierra">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:py-20 lg:grid lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] lg:gap-14">
          <div>
            <h2 id="titulo-limites" className={title}>Lo que este mapa no hace</h2>
            <ul className="mt-6 max-w-[60ch] text-lg">
              <li className="border-t-2 border-ink py-4"><strong>No avisa cuándo habrá una inundación.</strong> No usa datos de lluvia ni emite alertas.</li>
              <li className="border-t-2 border-ink py-4"><strong>Un nivel bajo no garantiza que no se inunde.</strong> Compara zonas entre sí.</li>
              {preliminary && <li className="border-t-2 border-ink py-4"><strong>Todavía no está validado.</strong> {map?.auc != null && `Su acierto (AUC-ROC ${fmtNumber(map.auc, 2)}, Brier ${fmtNumber(map.brier, 2)}) no llega a la meta del proyecto (0,92 y 0,10). `}Tómalo como una primera orientación.</li>}
            </ul>
          </div>
          <a href="tel:911" className="cartela mt-8 block self-center p-6 text-center lg:mt-0">
            <Phone size={34} className="mx-auto" aria-hidden="true" />
            <span className="mt-3 block text-lg">¿Hay una inundación ahora?</span>
            <span className="block text-[44px] font-extrabold leading-tight underline">ECU 911</span>
          </a>
        </div>
      </section>

      <section id="como-funciona" aria-labelledby="titulo-como" className="bg-white">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:py-20 lg:grid lg:grid-cols-2 lg:gap-14">
          <div>
            <h2 id="titulo-como" className={title}>Cómo se hizo</h2>
            <p className="mt-4 max-w-[52ch] text-muted">El sistema tiene seis módulos. Del 1 al 5 van en orden, del dato al mapa; el 6 controla quién puede hacer cada cosa.</p>
            <ol className="mt-7 border-t-2 border-ink">
              {MODULES.map((module) => <li key={module.number} className="grid grid-cols-[2.75rem_minmax(0,1fr)] gap-4 border-b border-line py-4">
                <span aria-hidden="true" className="num grid h-11 w-11 place-items-center rounded-full border-[3px] border-ink text-lg font-extrabold">{module.number}</span>
                <div>
                  <h3 className="text-xl font-extrabold">{module.name}</h3>
                  <p className="mt-1">{module.plain}</p>
                  <p className="mt-1 text-sm text-muted">{module.detail}</p>
                </div>
              </li>)}
            </ol>
          </div>
          <figure className="mt-10 lg:sticky lg:top-6 lg:mt-0 lg:self-start">
            <img src="/img/carta-1879.jpg" width="1280" height="1068" loading="lazy" alt="Carta geográfica antigua de la provincia de Esmeraldas, dibujada a mano, con sus ríos, cerros y poblaciones." className="w-full border-2 border-ink" />
            <Credit>Carta geográfica de la provincia de Esmeraldas, Teodoro Wolf, hacia 1879 (dominio público). La provincia ya se dibujó a mano; este mapa se calcula con datos de relieve y satélite.</Credit>
          </figure>
        </div>
      </section>
    </main>

    <footer className="pb-safe bg-ink text-white">
      <div className="mx-auto max-w-6xl space-y-2 px-4 py-9 text-[15px]">
        <p>GeoFlood-AI · Proyecto académico sobre la ciudad de Esmeraldas, Ecuador. No es un mapa oficial.</p>
        <p className="text-agua">Carta de la portada: mapa del proyecto con calles, ríos y costa © colaboradores de <a className="underline" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> (ODbL). Fotos y carta antigua: <a className="underline" href="https://commons.wikimedia.org/" target="_blank" rel="noreferrer">Wikimedia Commons</a>.</p>
      </div>
    </footer>
  </div>
}
