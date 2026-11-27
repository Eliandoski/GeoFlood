const env = import.meta.env

// Solo valores públicos: la clave secreta de Supabase nunca llega al navegador.
export const SUPABASE_URL = (env.VITE_SUPABASE_URL || '').replace(/\/+$/, '')
export const SUPABASE_KEY = env.VITE_SUPABASE_PUBLISHABLE_KEY || ''
export const API_URL = (env.VITE_API_URL || '').replace(/\/+$/, '')
export const isConfigured = Boolean(SUPABASE_URL && SUPABASE_KEY)
