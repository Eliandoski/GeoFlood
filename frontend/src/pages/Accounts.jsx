// RF-016 · Alta, modificación y desactivación de cuentas. La API y la base comprueban el permiso.
import { useState } from 'react'
import { UserPlus } from 'lucide-react'
import { Empty, Field, ListSkeleton, Notice, PageHeader, RefreshButton, useLoad } from '../components/ui'
import { MIN_PASSWORD, ROLES, ROLE_NAME, randomPassword } from '../lib/admin'
import { createAccount, listAccounts, resetPassword, updateAccount } from '../lib/api'
import { fmtDate } from '../lib/labels'
import { useAuth } from '../state/AuthContext'

function RoleBoxes({ prefix, value, onChange }) {
  const toggle = (code) => onChange(value.includes(code) ? value.filter((r) => r !== code) : [...value, code])
  return <fieldset className="min-w-0"><legend className="label">Roles</legend>
    <ul className="space-y-1">{ROLES.map(([code, name, hint]) => <li key={code}><label className="flex cursor-pointer items-start gap-3 py-1">
      <input type="checkbox" id={`${prefix}-${code}`} className="mt-1 h-5 w-5 shrink-0" checked={value.includes(code)} onChange={() => toggle(code)} />
      <span><span className="font-semibold">{name}</span> <span className="text-sm text-muted">{hint}</span></span>
    </label></li>)}</ul>
  </fieldset>
}

function PasswordField({ id, value, onChange }) {
  return <div className="space-y-2">
    <Field id={id} label="Contraseña inicial" type="text" autoComplete="off" spellCheck={false} required minLength={MIN_PASSWORD} maxLength={72} value={value} onChange={(e) => onChange(e.target.value)} hint="Entrégasela a la persona por un medio seguro. No se vuelve a mostrar; podrá cambiarla en «Cuenta»." error={`Escribe al menos ${MIN_PASSWORD} caracteres.`} />
    <button type="button" className="btn-ghost -ml-3" onClick={() => onChange(randomPassword())}>Generar una</button>
  </div>
}

function NewAccount({ onDone }) {
  const empty = { full_name: '', email: '', password: '', roles: [] }
  const [form, setForm] = useState(empty)
  const [state, setState] = useState({})
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }))
  const submit = async (event) => {
    event.preventDefault()
    if (!form.roles.length) { setState({ error: 'Elige al menos un rol.' }); return }
    setState({ busy: true })
    try { await createAccount(form); setState({ done: `Cuenta creada para ${form.email}.` }); setForm(empty); onDone() } catch (e) { setState({ error: e.message }) }
  }
  return <details className="card">
    <summary className="cursor-pointer text-lg font-bold">Nueva cuenta</summary>
    <form onSubmit={submit} className="mt-4 space-y-4">
      <Field id="new-name" label="Nombre" required minLength={2} maxLength={160} value={form.full_name} onChange={(e) => set('full_name')(e.target.value)} />
      <Field id="new-email" label="Correo electrónico" type="email" autoComplete="off" spellCheck={false} required value={form.email} onChange={(e) => set('email')(e.target.value)} error="Escribe un correo válido." />
      <PasswordField id="new-password" value={form.password} onChange={set('password')} />
      <RoleBoxes prefix="new" value={form.roles} onChange={set('roles')} />
      {state.error && <Notice kind="error">{state.error}</Notice>}
      <button type="submit" className="btn-primary w-full sm:w-auto" disabled={state.busy}>{state.busy ? <span className="spinner" aria-hidden="true" /> : <UserPlus size={18} aria-hidden="true" />}Crear cuenta</button>
    </form>
    {state.done && <div className="mt-3"><Notice kind="ok">{state.done}</Notice></div>}
  </details>
}

function AccountRow({ account, own, onDone }) {
  const [name, setName] = useState(account.full_name)
  const [roles, setRoles] = useState(account.roles)
  const [password, setPassword] = useState('')
  const [state, setState] = useState({})
  const run = async (action, done) => {
    setState({ busy: true })
    try { await action(); setState({ done }); onDone() } catch (e) { setState({ error: e.message }) }
  }
  const save = (event) => { event.preventDefault(); run(() => updateAccount(account.user_id, { full_name: name, roles, is_active: account.is_active }), 'Cambios guardados.') }
  const toggle = () => {
    if (account.is_active && !window.confirm(`¿Desactivar la cuenta ${account.email}? No podrá ingresar; su historial se conserva.`)) return
    run(() => updateAccount(account.user_id, { full_name: name, roles, is_active: !account.is_active }), account.is_active ? 'Cuenta desactivada.' : 'Cuenta activada.')
  }
  const reset = (event) => { event.preventDefault(); run(async () => { await resetPassword(account.user_id, password); setPassword('') }, 'Contraseña restablecida.') }

  return <li className="panel p-4">
    <details>
      <summary className="cursor-pointer">
        <span className="font-bold">{account.full_name || account.email}</span>{own && <span className="text-muted"> (tú)</span>}
        <span className="mt-1 block break-all text-sm text-muted">{account.email}</span>
        <span className="mt-2 flex flex-wrap gap-1.5">
          <span className={`badge ${account.is_active ? 'bg-leaf text-leaf-ink' : 'bg-rose text-rose-ink'}`}>{account.is_active ? 'Activa' : 'Desactivada'}</span>
          {account.roles.map((r) => <span key={r} className="badge bg-plano-50 text-plano">{ROLE_NAME[r]}</span>)}
          {!account.roles.length && <span className="badge bg-sand text-sand-ink">Sin rol</span>}
        </span>
      </summary>
      <div className="mt-4 space-y-5 border-t border-line pt-4">
        <p className="text-sm text-muted">Creada: <span className="num">{fmtDate(account.created_at)}</span> · Último ingreso: <span className="num">{account.last_sign_in_at ? fmtDate(account.last_sign_in_at) : 'nunca'}</span></p>
        <form onSubmit={save} className="space-y-4">
          <Field id={`name-${account.user_id}`} label="Nombre" maxLength={160} value={name} onChange={(e) => setName(e.target.value)} />
          <RoleBoxes prefix={account.user_id} value={roles} onChange={setRoles} />
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-primary" disabled={state.busy}>Guardar cambios</button>
            {!own && <button type="button" className="btn-secondary" onClick={toggle} disabled={state.busy}>{account.is_active ? 'Desactivar' : 'Activar'}</button>}
          </div>
        </form>
        {!own && <form onSubmit={reset} className="space-y-2 border-t border-line pt-4">
          <PasswordField id={`password-${account.user_id}`} value={password} onChange={setPassword} />
          <button type="submit" className="btn-secondary" disabled={state.busy}>Restablecer contraseña</button>
        </form>}
        {state.error && <Notice kind="error">{state.error}</Notice>}
        {state.done && <Notice kind="ok">{state.done}</Notice>}
      </div>
    </details>
  </li>
}

export default function Accounts() {
  const { can, session } = useAuth()
  const allowed = can('users.manage')
  const { data, error, loading, load } = useLoad(() => allowed ? listAccounts() : Promise.resolve(null), [allowed])

  if (!allowed) return <><PageHeader title="Cuentas y roles" back="/tecnico/cuenta" /><Empty title="Tu cuenta no puede administrar cuentas" /></>
  return <div className="space-y-4">
    <PageHeader title="Cuentas y roles" subtitle="Desactivar conserva el historial de operaciones." back="/tecnico/cuenta" actions={<RefreshButton onClick={() => load()} loading={loading} />} />
    {error && <Notice kind="error">{error}</Notice>}
    <NewAccount onDone={() => load(true)} />
    {loading && !data && <ListSkeleton />}
    <ul className="space-y-3">{data?.accounts.map((a) => <AccountRow key={a.user_id} account={a} own={a.user_id === session.user.id} onDone={() => load(true)} />)}</ul>
  </div>
}
