// Cuenta propia y accesos de administración.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, ClipboardList, KeyRound, LogOut, Users } from 'lucide-react'
import { Field, Notice, PageHeader } from '../components/ui'
import { MIN_PASSWORD } from '../lib/admin'
import { supabase } from '../lib/supabase'
import { useAuth } from '../state/AuthContext'

function Entry({ to, icon: Icon, title, children }) {
  return <li><Link to={to} className="panel flex items-center gap-3 p-4 transition-colors hover:border-plano/60">
    <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-plano-50 text-plano"><Icon size={22} aria-hidden="true" /></span>
    <span className="min-w-0 flex-1"><span className="block font-bold">{title}</span><span className="text-sm text-muted">{children}</span></span>
    <ChevronRight className="shrink-0 text-plano" aria-hidden="true" />
  </Link></li>
}

export default function Account() {
  const { access, session, can, signOut } = useAuth()
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [state, setState] = useState({})
  const mismatch = repeat !== '' && password !== repeat

  const submit = async (event) => {
    event.preventDefault()
    if (password !== repeat) { setState({ error: 'Las dos contraseñas no coinciden.' }); return }
    setState({ busy: true })
    const { error } = await supabase.auth.updateUser({ password })
    if (error) { console.error(error); setState({ error: 'No se pudo cambiar la contraseña. Puede que sea igual a la anterior o demasiado débil; vuelve a ingresar e inténtalo.' }); return }
    setPassword(''); setRepeat(''); setState({ done: true })
  }

  return <div className="space-y-4">
    <PageHeader title="Cuenta" subtitle={access?.full_name || session?.user?.email} />
    <p className="-mt-3 text-muted">{access?.roles?.map((r) => r.name).join(', ')}</p>

    {(can('users.manage') || can('audit.read')) && <ul className="space-y-3">
      {can('users.manage') && <Entry to="/tecnico/cuentas" icon={Users} title="Cuentas y roles">Crear, modificar y desactivar cuentas.</Entry>}
      {can('audit.read') && <Entry to="/tecnico/bitacora" icon={ClipboardList} title="Bitácora e incidentes">Quién hizo qué, y registro de incidentes y cambios.</Entry>}
    </ul>}

    <form onSubmit={submit} className="card space-y-4">
      <h2 className="flex items-center gap-2 text-lg font-bold"><KeyRound size={20} aria-hidden="true" />Cambiar mi contraseña</h2>
      <Field id="new-password" label="Contraseña nueva" type="password" autoComplete="new-password" required minLength={MIN_PASSWORD} maxLength={72} value={password} onChange={(e) => setPassword(e.target.value)} hint={`Al menos ${MIN_PASSWORD} caracteres.`} error={`Escribe al menos ${MIN_PASSWORD} caracteres.`} />
      <Field id="repeat-password" label="Repite la contraseña" type="password" autoComplete="new-password" required value={repeat} onChange={(e) => setRepeat(e.target.value)} />
      {mismatch && <p className="text-sm font-semibold text-mark-ink">Las dos contraseñas no coinciden.</p>}
      {state.error && <Notice kind="error">{state.error}</Notice>}
      {state.done && <Notice kind="ok">Contraseña cambiada.</Notice>}
      <button type="submit" className="btn-primary w-full sm:w-auto" disabled={state.busy}>{state.busy && <span className="spinner" aria-hidden="true" />}Guardar contraseña</button>
    </form>

    <button type="button" className="btn-secondary w-full sm:w-auto" onClick={signOut}><LogOut size={18} aria-hidden="true" />Cerrar sesión</button>
  </div>
}
