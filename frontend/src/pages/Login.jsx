import { useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { Eye, EyeOff } from 'lucide-react'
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

  return <div className="min-h-[100dvh]">
    <header className="plano-grid pt-safe text-white"><div className="mx-auto flex h-16 max-w-md items-center px-4"><Link to="/"><Brand /></Link></div></header>
    <main className="rise mx-auto max-w-md px-4 pb-10 pt-8">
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
