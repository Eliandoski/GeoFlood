import { useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { Eye, EyeOff } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/Shell'
import { Field, Notice } from '../components/ui'
import { useAuth } from '../state/AuthContext'

export default function Login() {
  const { session, signIn } = useAuth()
  const { state } = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  if (session) return <Navigate to={state?.from || '/tecnico'} replace />

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true); setError('')
    try { await signIn(email.trim(), password) } catch (e) { setError(e.message); setBusy(false) }
  }

  return <div className="min-h-[100dvh] bg-wash lg:grid lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
    <div className="flex flex-col justify-between gap-8 bg-ink p-5 lg:p-10">
      <Link to="/" aria-label="GeoFlood Esmeraldas, inicio"><Brand onDark /></Link>
      <div className="max-lg:hidden">
        <p className="max-w-[24ch] text-[34px] font-extrabold leading-tight text-white">Datos, modelos y mapas de inundación de Esmeraldas.</p>
        <span aria-hidden="true" className="mt-8 flex h-3 max-w-sm overflow-hidden rounded-full">{['#86b6ef', '#5598e7', '#2a78d6', '#1c5cab', '#0d366b'].map((color) => <span key={color} className="flex-1" style={{ background: color }} />)}</span>
      </div>
    </div>
    <main className="rise mx-auto w-full max-w-md self-center px-4 py-8">
      <h1 className="text-[28px] font-extrabold">Acceso técnico</h1>
      <p className="mt-1 text-muted">Para el personal técnico y administrativo. El visor público no necesita cuenta.</p>
      <form onSubmit={submit} className="card mt-6 space-y-4">
        {error && <Notice kind="error">{error}</Notice>}
        <Field id="email" label="Correo electrónico" type="email" autoComplete="username" spellCheck={false} required value={email} onChange={(e) => setEmail(e.target.value)} error="Escribe un correo válido." />
        <div>
          <Field id="password" label="Contraseña" type={show ? 'text' : 'password'} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} enterKeyHint="done" error="Escribe tu contraseña." />
          <button type="button" className="btn-ghost -ml-3 mt-1" aria-pressed={show} onClick={() => setShow((v) => !v)}>{show ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}{show ? 'Ocultar contraseña' : 'Mostrar contraseña'}</button>
        </div>
        <button type="submit" className="btn-primary w-full" disabled={busy}>{busy && <span className="spinner" aria-hidden="true" />}Ingresar</button>
        <p className="text-sm text-muted">¿Olvidaste tu contraseña o necesitas una cuenta? Pídela a quien administra el sistema.</p>
      </form>
    </main>
  </div>
}
