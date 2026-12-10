// Armazón del panel técnico, organizado en los seis módulos de la ERS.
import { useEffect, useState } from 'react'
import { LogOut, Menu, X } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { MODULES, moduleOf } from '../lib/modules'
import { useAuth } from '../state/AuthContext'

export function Brand() {
  return <span className="flex items-center gap-2.5 text-[19px] font-extrabold leading-none text-white">
    <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true"><path d="M2 2h24v24H2z" fill="#F4C85A" /><path d="M2 15c4-3 8-3 12 0s8 3 12 0v11H2z" fill="#8FD8D2" /></svg>
    GeoFlood<span className="font-normal text-white/80 max-[420px]:hidden">Esmeraldas</span>
  </span>
}

export function SiteHeader({ children }) {
  return <header className="pt-safe bg-ink text-white print:hidden">
    <div className="flex h-14 items-center justify-between gap-3 px-4 lg:px-6">
      <Link to="/" aria-label="GeoFlood Esmeraldas, inicio"><Brand /></Link>
      {children}
    </div>
  </header>
}

export const headerLink = 'inline-flex min-h-11 items-center gap-2 px-2.5 text-[15px] font-bold text-white underline-offset-4 hover:underline'

function ModuleNav({ onNavigate }) {
  const { can } = useAuth()
  const { pathname } = useLocation()
  const current = moduleOf(pathname)
  return <nav aria-label="Módulos">
    <ol>
      {MODULES.map((module) => {
        const links = module.links.filter(([, , permission]) => !permission || can(permission))
        const active = current === module.number
        return <li key={module.number} className="border-b border-white/20">
          <p className={`flex items-center gap-2.5 px-3 pt-3 text-[15px] font-extrabold ${active ? 'text-tierra' : 'text-white'}`}>
            <span aria-hidden="true" className={`num grid h-6 w-6 shrink-0 place-items-center text-[13px] ${active ? 'bg-tierra text-ink' : 'border-2 border-agua text-agua'}`}>{module.number}</span>
            {module.name}
          </p>
          <ul className="pb-2 pl-11 pr-2">
            {links.map(([to, label]) => <li key={to}>
              <Link to={to} onClick={onNavigate} aria-current={pathname === to ? 'page' : undefined} className="block py-1.5 text-[15px] text-white underline decoration-white/30 decoration-1 hover:decoration-white hover:decoration-2 aria-[current=page]:font-extrabold aria-[current=page]:decoration-tierra aria-[current=page]:decoration-4">{label}</Link>
            </li>)}
          </ul>
        </li>
      })}
    </ol>
  </nav>
}

export default function Shell({ children }) {
  const { access, session, signOut } = useAuth()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  useEffect(() => setOpen(false), [pathname])
  const roles = access?.roles?.map((r) => r.name).join(', ') || 'Sin rol asignado'
  const name = access?.full_name || session?.user?.email

  return <div className="min-h-[100dvh]">
    <SiteHeader>
      <div className="flex items-center gap-1">
        <Link to="/mapa" className={`${headerLink} max-sm:hidden`}>Visor público</Link>
        <button type="button" onClick={signOut} className={headerLink}><LogOut size={18} aria-hidden="true" /><span className="max-sm:sr-only">Cerrar sesión</span></button>
        <button type="button" className={`${headerLink} lg:hidden`} aria-expanded={open} aria-controls="menu-modulos" onClick={() => setOpen((v) => !v)}>{open ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}Módulos</button>
      </div>
    </SiteHeader>
    {open && <div id="menu-modulos" className="border-t border-white/20 bg-ink lg:hidden print:hidden"><ModuleNav onNavigate={() => setOpen(false)} /><Link to="/mapa" className="btn-ghost m-2 !text-white">Ir al visor público</Link></div>}

    <div className="lg:grid lg:min-h-[calc(100dvh-3.5rem)] lg:grid-cols-[18rem_minmax(0,1fr)] print:!min-h-0">
      <aside className="hidden bg-ink text-white lg:block print:!hidden">
        <div className="sticky top-0 max-h-[100dvh] overflow-y-auto pb-6">
          <p className="border-y border-white/20 px-3 py-3 text-sm text-agua"><span className="block truncate font-bold text-white">{name}</span>{roles}</p>
          <ModuleNav />
        </div>
      </aside>
      <main className="rise w-full min-w-0 px-4 pb-16 pt-5 sm:px-6 lg:px-10 lg:pt-8 print:!p-0"><div className="mx-auto max-w-4xl">{children}</div></main>
    </div>
  </div>
}
