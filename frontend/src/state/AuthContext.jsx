import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { supabase } from '../lib/supabase'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [session, setSession] = useState(undefined) // undefined = todavía comprobando
  const [access, setAccess] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!supabase) { setSession(null); return }
    supabase.auth.getSession().then(({ data }) => setSession(data.session))
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next))
    return () => data.subscription.unsubscribe()
  }, [])

  const userId = session?.user?.id
  const loadAccess = useCallback(async () => {
    if (!userId) { setAccess(null); return }
    setError('')
    const { data, error: failure } = await supabase.rpc('my_access')
    if (failure) { console.error(failure); setError('No se pudieron leer los permisos de tu cuenta.'); return }
    setAccess(data || { roles: [], permissions: [] })
  }, [userId])

  useEffect(() => { setAccess(null); loadAccess() }, [loadAccess])

  const value = {
    session,
    access,
    error,
    reload: loadAccess,
    // Solo oculta controles: el permiso real se comprueba en la API y con RLS.
    can: (permission) => Boolean(access?.permissions?.includes(permission)),
    signIn: async (email, password) => {
      const { error: failure } = await supabase.auth.signInWithPassword({ email, password })
      if (failure) throw new Error(failure.status === 400 ? 'Correo o contraseña incorrectos.' : 'No se pudo iniciar sesión. Inténtalo de nuevo.')
    },
    signOut: () => supabase.auth.signOut()
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)
