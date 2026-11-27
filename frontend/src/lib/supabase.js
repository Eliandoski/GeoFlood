import { createClient } from '@supabase/supabase-js'
import { SUPABASE_KEY, SUPABASE_URL, isConfigured } from './env'
import { collectPages } from './geometry'

export const supabase = isConfigured ? createClient(SUPABASE_URL, SUPABASE_KEY) : null

// Convierte la respuesta { data, error } en una promesa que falla con un mensaje legible.
export async function unwrap(query, message = 'No se pudo consultar la información.') {
  const { data, error } = await query
  if (error) {
    console.error(error)
    throw new Error(message)
  }
  return data
}

export const fetchGeometry = (rpcName, versionId) => collectPages((after) =>
  unwrap(supabase.rpc(rpcName, { p_version: versionId, p_after: after }), 'No se pudo leer la geometr\u00eda.'))
