import { Suspense, lazy, useEffect } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import ErrorBoundary from './components/ErrorBoundary'
import Shell from './components/Shell'
import { Empty, ListSkeleton, Notice } from './components/ui'
import { isConfigured } from './lib/env'
import Landing from './pages/Landing'
import { useAuth } from './state/AuthContext'

// El panel técnico se descarga solo cuando se usa.
const PublicViewer = lazy(() => import('./pages/PublicViewer'))
const Login = lazy(() => import('./pages/Login'))
const Layers = lazy(() => import('./pages/Layers'))
const NewImport = lazy(() => import('./pages/NewImport'))
const VersionDetail = lazy(() => import('./pages/VersionDetail'))
const Variables = lazy(() => import('./pages/Variables'))
const RunDetail = lazy(() => import('./pages/RunDetail'))
const Models = lazy(() => import('./pages/Models'))
const ModelDetail = lazy(() => import('./pages/ModelDetail'))
const ModelReport = lazy(() => import('./pages/ModelReport'))
const Account = lazy(() => import('./pages/Account'))
const Accounts = lazy(() => import('./pages/Accounts'))
const Audit = lazy(() => import('./pages/Audit'))
const Maps = lazy(() => import('./pages/Maps'))
const Publication = lazy(() => import('./pages/Publication'))

const Loading = () => <div className="mx-auto max-w-3xl p-6"><ListSkeleton /></div>

function Technical({ children }) {
  const { session, access, error, can, reload, signOut } = useAuth()
  const location = useLocation()
  if (session === undefined) return <Loading />
  if (!session) return <Navigate to="/acceso" replace state={{ from: location.pathname }} />
  if (error) return <Shell><Notice kind="error" action={<button type="button" className="btn-secondary" onClick={reload}>Reintentar</button>}>{error}</Notice></Shell>
  if (!access) return <Loading />
  if (!can('layers.read')) return <Shell><Empty title="Tu cuenta no tiene un rol asignado" action={<button type="button" className="btn-secondary" onClick={signOut}>Cerrar sesión</button>}>Pide a quien administra el sistema que te asigne un rol para ver las capas internas.</Empty></Shell>
  return <Shell><Suspense fallback={<ListSkeleton />}>{children}</Suspense></Shell>
}

export default function App() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    const target = hash && document.getElementById(hash.slice(1))
    if (target) target.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [pathname, hash])

  if (!isConfigured) return <main className="mx-auto max-w-lg p-6"><Notice kind="error" title="Falta la configuración">Define <code>VITE_SUPABASE_URL</code> y <code>VITE_SUPABASE_PUBLISHABLE_KEY</code> y vuelve a compilar.</Notice></main>

  // La clave por ruta permite salir de una pantalla que falló.
  return <ErrorBoundary key={pathname}><Suspense fallback={<Loading />}>
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/mapa" element={<PublicViewer />} />
      <Route path="/acceso" element={<Login />} />
      <Route path="/tecnico" element={<Technical><Layers /></Technical>} />
      <Route path="/tecnico/importar" element={<Technical><NewImport /></Technical>} />
      <Route path="/tecnico/capas/:id" element={<Technical><VersionDetail /></Technical>} />
      <Route path="/tecnico/variables" element={<Technical><Variables /></Technical>} />
      <Route path="/tecnico/variables/:id" element={<Technical><RunDetail /></Technical>} />
      <Route path="/tecnico/modelos" element={<Technical><Models /></Technical>} />
      <Route path="/tecnico/modelos/:id" element={<Technical><ModelDetail /></Technical>} />
      <Route path="/tecnico/modelos/:id/reporte" element={<Technical><ModelReport /></Technical>} />
      <Route path="/tecnico/mapas" element={<Technical><Maps /></Technical>} />
      <Route path="/tecnico/publicacion" element={<Technical><Publication /></Technical>} />
      <Route path="/tecnico/cuenta" element={<Technical><Account /></Technical>} />
      <Route path="/tecnico/cuentas" element={<Technical><Accounts /></Technical>} />
      <Route path="/tecnico/bitacora" element={<Technical><Audit /></Technical>} />
      <Route path="*" element={<main className="mx-auto max-w-lg p-6"><Empty title="Esta página no existe" action={<Link to="/mapa" className="btn-primary">Ir al mapa</Link>} /></main>} />
    </Routes>
  </Suspense></ErrorBoundary>
}
