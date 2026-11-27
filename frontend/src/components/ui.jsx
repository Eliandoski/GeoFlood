// Componentes generales adaptados de Alertas Esmeraldas.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ArrowLeft, CheckCircle2, CircleDashed, FlaskConical, Globe, Info, RefreshCw, TriangleAlert } from 'lucide-react'
import { VERSION_STATUS } from '../lib/labels'

export function useLoad(fn, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const sequence = useRef(0)
  // `quiet`: refresco en segundo plano, sin vaciar la pantalla.
  const load = useCallback((quiet = false) => {
    const current = ++sequence.current
    if (!quiet) { setError(''); setLoading(true) }
    return fn()
      .then((result) => { if (current === sequence.current) { setData(result); setError('') } })
      .catch((e) => { if (current === sequence.current) setError(e.message) })
      .finally(() => { if (current === sequence.current) setLoading(false) })
  }, deps) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { setData(null); load() }, [load])
  useEffect(() => {
    const onVisible = () => { if (document.visibilityState === 'visible') load(true) }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [load])
  return { data, error, loading, load }
}

export function usePolling(active, callback, interval = 3000) {
  const saved = useRef(callback)
  saved.current = callback
  useEffect(() => {
    if (!active) return
    const id = setInterval(() => { if (document.visibilityState === 'visible') saved.current() }, interval)
    return () => clearInterval(id)
  }, [active, interval])
}

export function StatusBadge({ status }) {
  const s = VERSION_STATUS[status] || { label: status, tone: 'bg-plano-50 text-plano' }
  const busy = status === 'queued' || status === 'processing'
  return <span className={`badge ${s.tone}`} data-status={status}>{busy && <span className="spinner" aria-hidden="true" />}{s.label}</span>
}

export const TestBadge = () => <span className="badge border border-dashed border-sand-ink bg-sand text-sand-ink"><FlaskConical size={14} aria-hidden="true" />Material de prueba</span>
export const PublishedBadge = () => <span className="badge bg-plano text-white"><Globe size={14} aria-hidden="true" />Publicada</span>

export function PageHeader({ title, subtitle, back, actions }) {
  return <header className="mb-5 sm:mb-7">
    {back && <Link to={back} className="btn-ghost -ml-3 mb-1"><ArrowLeft size={20} aria-hidden="true" />Volver</Link>}
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0 flex-1 basis-64"><h1 className="break-words text-[28px] font-extrabold sm:text-[34px]">{title}</h1>{subtitle && <p className="mt-1 text-muted">{subtitle}</p>}</div>
      {actions}
    </div>
  </header>
}

// Nombres completos: Tailwind elimina del CSS las clases que se arman por partes.
const NOTICES = { info: ['notice-info', Info], ok: ['notice-ok', CheckCircle2], warn: ['notice-warn', TriangleAlert], error: ['notice-error', AlertCircle] }

export function Notice({ kind = 'info', title, children, action }) {
  const [style, Icon] = NOTICES[kind]
  return <div role={kind === 'error' ? 'alert' : 'status'} className={`${style} rise`}>
    <Icon className="mt-0.5 shrink-0" size={19} aria-hidden="true" />
    <div className="min-w-0 flex-1 break-words">{title && <p className="font-bold">{title}</p>}{children}{action && <div className="mt-2">{action}</div>}</div>
  </div>
}

export function ListSkeleton({ rows = 3 }) {
  return <div className="space-y-3" aria-busy="true" aria-label="Cargando">{Array.from({ length: rows }, (_, i) => <div key={i} className="panel space-y-2.5 p-4"><div className="skeleton h-5 w-2/3" /><div className="skeleton h-4 w-1/2" /></div>)}</div>
}

export function Empty({ icon: Icon = CircleDashed, title, children, action }) {
  return <div className="panel flex flex-col items-center px-6 py-10 text-center"><span className="grid h-14 w-14 place-items-center rounded-2xl bg-plano-50 text-plano"><Icon size={26} aria-hidden="true" /></span><p className="mt-4 text-lg font-bold">{title}</p>{children && <p className="mt-1 max-w-sm text-muted">{children}</p>}{action && <div className="mt-5">{action}</div>}</div>
}

export function FilterTabs({ value, onChange, tabs, label = 'Filtrar' }) {
  return <div role="group" aria-label={label} className="mb-4 flex flex-wrap gap-2">
    {tabs.map((t) => <button key={t.id} type="button" aria-pressed={value === t.id} onClick={() => onChange(t.id)} className={`inline-flex shrink-0 items-center gap-2 rounded-full border-[1.5px] px-4 py-2 text-[15px] font-semibold transition-colors ${value === t.id ? 'border-plano bg-plano text-white' : 'border-line bg-white text-ink hover:border-plano/50'}`} style={{ minHeight: 44 }}>
      {t.label}{t.count != null && <span className={`num rounded-full px-1.5 text-[13px] ${value === t.id ? 'bg-white/20' : 'bg-plano-50 text-plano'}`}>{t.count}</span>}
    </button>)}
  </div>
}

export function RefreshButton({ onClick, loading }) {
  return <button type="button" className="btn-ghost" onClick={onClick} disabled={loading}><RefreshCw size={18} className={loading ? 'animate-spin' : ''} aria-hidden="true" />Actualizar</button>
}

// Una sola región viva para toda la página anuncia el error al salir de un campo.
let announcer
let announceTimer
function announce(text) {
  if (!announcer) {
    announcer = document.createElement('div')
    announcer.className = 'sr-only'
    announcer.setAttribute('aria-live', 'polite')
    document.body.append(announcer)
  }
  clearTimeout(announceTimer)
  announcer.textContent = ''
  // Espera a que el lector termine de anunciar el campo que recibe el foco.
  if (text) announceTimer = setTimeout(() => { announcer.textContent = text }, 500)
}

/**
 * Campo con etiqueta, ayuda y mensaje de error. El error aparece solo tras la interacción
 * (`:user-invalid`) y se enlaza al campo para los lectores de pantalla.
 */
export function Field({ id, label, hint, error, as: Control = 'input', children, ...props }) {
  const [invalid, setInvalid] = useState(false)
  const sync = (event) => {
    let now
    try { now = event.target.matches(':user-invalid') } catch { now = !event.target.validity.valid }
    setInvalid(now)
    if (event.type === 'blur' && now && !invalid) announce(`${label}: ${error || 'Completa este campo.'}`)
    if (!now && invalid) announce('')
  }
  const describedBy = [hint && `${id}-ayuda`, invalid && `${id}-error`].filter(Boolean).join(' ') || undefined
  return <div>
    <label className="label" htmlFor={id}>{label}</label>
    <Control
      id={id} name={id} className="field" {...props}
      aria-invalid={invalid} aria-describedby={describedBy}
      onBlur={(e) => { sync(e); props.onBlur?.(e) }}
      onInvalid={(e) => { setInvalid(true); props.onInvalid?.(e) }}
      onChange={(e) => { if (invalid) sync(e); props.onChange?.(e) }}
    >{children}</Control>
    <span id={`${id}-error`} className="field-error">{error || 'Completa este campo.'}</span>
    {hint && <span id={`${id}-ayuda`} className="hint">{hint}</span>}
  </div>
}
