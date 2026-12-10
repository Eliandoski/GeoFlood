// Armazón del panel técnico, organizado en los seis módulos de la ERS, y cabecera de las páginas públicas.
import { useEffect, useState } from 'react'
import { BrainCircuit, Database, LogOut, Map as MapIcon, Menu, Share2, SlidersHorizontal, SquareArrowOutUpRight, Users, X } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { MODULES, moduleOf } from '../lib/modules'
import { useAuth } from '../state/AuthContext'

export const MODULE_ICONS = [Database, SlidersHorizontal, BrainCircuit, MapIcon, Share2, Users]

export function Brand({ onDark = false }) {
  return <span className={`flex items-center gap-2.5 text-[19px] font-extrabold leading-none ${onDark ? 'text-white' : 'text-ink'}`}>
    <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="#0F766E" /><path d="M5 18c3.7-3 7.3-3 11 0s7.3 3 11 0M5 24c3.7-3 7.3-3 11 0s7.3 3 11 0" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" /><circle cx="16" cy="9" r="3.2" fill="#5EEAD4" /></svg>
    <span>GeoFlood<span className={`font-normal max-[420px]:hidden ${onDark ? 'text-white/70' : 'text-muted'}`}> Esmeraldas</span></span>
  </span>
}

export function SiteHeader({ children }) {
  return <header className="pt-safe border-b border-line bg-white print:hidden">
    <div className="flex h-16 items-center justify-between gap-3 px-4 lg:px-6">
      <Link to="/" aria-label="GeoFlood Esmeraldas, inicio"><Brand /></Link>
      {children}
    </div>
  </header>
}

export const headerLink = 'inline-flex min-h-11 items-center gap-2 rounded-lg px-3 text-[15px] font-bold text-ink transition-colors hover:bg-wash'

function ModuleNav({ onNavigate }) {
  const { can } = useAuth()
  const { pathname } = useLocation()
  const current = moduleOf(pathname)
  return <nav aria-label="Módulos">
    <ol className="space-y-0.5">
      {MODULES.map((module, i) => {
        const links = module.links.filter(([, , permission]) => !permission || can(permission))
        const active = current === module.number
        const Icon = MODULE_ICONS[i]
        return <li key={module.number} className={`rounded-xl px-2 py-1.5 ${active ? 'bg-white/[.08]' : ''}`}>
          <p className={`flex items-center gap-2.5 px-1 text-sm font-bold ${active ? 'text-menta' : 'text-white/65'}`}>
            <Icon size={17} className="shrink-0" aria-hidden="true" />{module.name}
          </p>
          <ul className="mt-0.5 pl-6">
            {links.map(([to, label]) => <li key={to}>
              <Link to={to} onClick={onNavigate} aria-current={pathname === to ? 'page' : undefined} className="flex min-h-8 items-center rounded-lg px-2.5 text-[15px] text-white transition-colors hover:bg-white/10 aria-[current=page]:bg-menta aria-[current=page]:font-bold aria-[current=page]:text-ink max-lg:min-h-11">{label}</Link>
            </li>)}
          </ul>
        </li>
      })}
    </ol>
  </nav>
}

function Session() {
  const { access, session, signOut } = useAuth()
  const roles = access?.roles?.map((r) => r.name).join(', ') || 'Sin rol asignado'
  const name = access?.full_name || session?.user?.email || ''
  return <div className="flex items-center gap-3 border-t border-white/10 px-4 py-3">
    <span aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-menta text-sm font-extrabold uppercase text-ink">{name.slice(0, 1)}</span>
    <p className="min-w-0 flex-1 text-sm leading-tight text-white"><span className="block truncate font-bold">{name}</span><span className="text-white/65">{roles}</span></p>
    <button type="button" onClick={signOut} className="grid h-11 w-11 shrink-0 place-items-center rounded-lg text-white transition-colors hover:bg-white/10" title="Cerrar sesión"><LogOut size={18} aria-hidden="true" /><span className="sr-only">Cerrar sesión</span></button>
  </div>
}

const viewerLink = 'flex min-h-11 items-center gap-2.5 rounded-lg px-3 text-[15px] font-bold text-white transition-colors hover:bg-white/10'

export default function Shell({ children }) {
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  useEffect(() => setOpen(false), [pathname])
  useEffect(() => {
    if (!open) return
    const close = (e) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [open])

  return <div className="min-h-[100dvh] bg-wash lg:grid lg:grid-cols-[17rem_minmax(0,1fr)] print:block print:bg-white">
    <aside className="hidden bg-ink lg:block print:!hidden">
      <div className="sticky top-0 flex h-[100dvh] flex-col">
        <Link to="/" className="px-4 py-4" aria-label="GeoFlood Esmeraldas, inicio"><Brand onDark /></Link>
        <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2 [color-scheme:dark]"><ModuleNav /></div>
        <div className="px-2 pb-2"><Link to="/mapa" className={viewerLink}><SquareArrowOutUpRight size={17} aria-hidden="true" />Visor público</Link></div>
        <Session />
      </div>
    </aside>

    <div className="min-w-0">
      <header className="pt-safe sticky top-0 z-[1100] bg-ink lg:hidden print:hidden">
        <div className="flex h-16 items-center justify-between gap-3 px-4">
          <Link to="/" aria-label="GeoFlood Esmeraldas, inicio"><Brand onDark /></Link>
          <button type="button" className={viewerLink} aria-expanded={open} aria-controls="menu-modulos" onClick={() => setOpen((v) => !v)}>{open ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}Módulos</button>
        </div>
        {open && <div id="menu-modulos" className="max-h-[calc(100dvh-4rem)] overflow-y-auto border-t border-white/10 bg-ink [color-scheme:dark]">
          <div className="px-2 py-2"><ModuleNav onNavigate={() => setOpen(false)} /><Link to="/mapa" className={viewerLink}><SquareArrowOutUpRight size={17} aria-hidden="true" />Visor público</Link></div>
          <Session />
        </div>}
      </header>
      <main className="rise w-full min-w-0 px-4 pb-16 pt-6 sm:px-6 lg:px-10 lg:pt-9 print:!p-0"><div className="mx-auto max-w-5xl">{children}</div></main>
    </div>
  </div>
}
