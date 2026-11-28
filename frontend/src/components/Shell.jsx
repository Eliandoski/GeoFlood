// Armazón adaptado de Alertas Esmeraldas: riel lateral en escritorio y barra inferior en móvil.
import { Brain, CircleUser, Grid3x3, Layers, LogOut, Map, Upload } from 'lucide-react'
import { Link, NavLink } from 'react-router-dom'
import { useAuth } from '../state/AuthContext'

export function Brand() {
  return <span className="flex items-center gap-2.5 text-[19px] font-extrabold text-white">
    <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#fff" fillOpacity=".14" /><path d="M7 7h6v6H7zM13 7h6v6h-6zM19 7h6v6h-6zM7 13h6v6H7zM19 13h6v6h-6zM7 19h6v6H7z" fill="none" stroke="#fff" strokeOpacity=".6" strokeWidth="1.4" /><path d="M13 13h6v6h-6zM13 19h6v6h-6zM19 19h6v6h-6z" fill="#BFDDF2" /></svg>
    GeoFlood-AI
  </span>
}

export default function Shell({ children }) {
  const { access, session, can, signOut } = useAuth()
  const links = [
    ['/tecnico', 'Capas', Layers],
    ...(can('layers.import') ? [['/tecnico/importar', 'Importar', Upload]] : []),
    ['/tecnico/variables', 'Variables', Grid3x3],
    ['/tecnico/modelos', 'Modelo', Brain],
    ['/tecnico/cuenta', 'Cuenta', CircleUser],
    ['/', 'Visor', Map]
  ]
  const roles = access?.roles?.map((r) => r.name).join(', ') || 'Sin rol asignado'
  const name = access?.full_name || session?.user?.email

  return <div className="min-h-[100dvh] lg:flex">
    <aside className="plano-grid hidden text-white print:!hidden lg:fixed lg:inset-y-0 lg:flex lg:w-72 lg:flex-col lg:p-6">
      <Link to="/"><Brand /></Link>
      <div className="mt-8 rounded-xl border border-white/15 bg-white/5 p-4"><p className="text-sm text-white/70">{roles}</p><p className="mt-0.5 truncate font-bold">{name}</p></div>
      <nav aria-label="Principal" className="mt-6 flex flex-col gap-1">{links.map(([to, label, Icon]) => <NavLink key={to} to={to} end className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3.5 py-3 font-semibold transition-colors ${isActive ? 'bg-white text-plano' : 'text-white/85 hover:bg-white/10'}`}><Icon size={20} aria-hidden="true" />{label}</NavLink>)}</nav>
      <button type="button" onClick={signOut} className="btn mt-auto justify-start px-3.5 text-white/85 hover:bg-white/10"><LogOut size={20} aria-hidden="true" />Cerrar sesión</button>
      <p className="mt-3 text-[13px] text-white/60">Proyecto académico · ciudad de Esmeraldas</p>
    </aside>

    <header className="plano-grid pt-safe sticky top-0 z-[600] text-white print:hidden lg:hidden"><div className="flex h-14 items-center justify-between gap-3 px-4"><Link to="/"><Brand /></Link><button type="button" onClick={signOut} className="btn-ghost -mr-3 text-white hover:bg-white/10"><LogOut size={18} aria-hidden="true" />Salir</button></div></header>

    <main className="rise w-full min-w-0 px-4 pb-32 pt-5 sm:px-6 lg:ml-72 lg:px-10 lg:pb-12 lg:pt-10 print:!ml-0 print:!p-0"><div className="mx-auto max-w-5xl">{children}</div></main>

    <nav aria-label="Principal" className="pb-safe fixed inset-x-0 bottom-0 z-[600] border-t-[1.5px] border-line bg-white shadow-float print:hidden lg:hidden">
      <div className="mx-auto flex h-[68px] max-w-lg items-stretch">
        {links.map(([to, label, Icon]) => <NavLink key={to} to={to} end className={({ isActive }) => `flex min-w-0 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-semibold min-[420px]:text-[13px] ${isActive ? 'text-plano' : 'text-muted'}`}>
          {({ isActive }) => <><span className={`grid h-8 w-12 place-items-center rounded-full transition-colors ${isActive ? 'bg-plano-50' : ''}`}><Icon size={22} strokeWidth={isActive ? 2.5 : 2} aria-hidden="true" /></span>{label}</>}
        </NavLink>)}
      </div>
    </nav>
  </div>
}
