import { API_URL } from './env'
import { supabase } from './supabase'

export class ApiError extends Error {
  constructor(message, code, status) {
    super(message)
    this.code = code
    this.status = status
  }
}

async function request(path, body, method = 'POST') {
  if (!API_URL) throw new ApiError('El servicio de procesamiento todavía no está configurado (VITE_API_URL).', 'api_not_configured')
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token
  if (!token) throw new ApiError('Tu sesión terminó. Vuelve a ingresar.', 'missing_token', 401)
  let response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers: { Authorization: `Bearer ${token}`, ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined
    })
  } catch {
    throw new ApiError('No se pudo contactar la API. Revisa tu conexión e inténtalo de nuevo.', 'api_unreachable')
  }
  const payload = await response.json().catch(() => null)
  const waking = [502, 503, 504].includes(response.status) && !payload?.error
  if (!response.ok) throw new ApiError(waking ? 'El servicio está arrancando. Espera un minuto y vuelve a intentarlo.' : payload?.error?.message || `La API respondió con un error (${response.status}).`, payload?.error?.code, response.status)
  return payload
}

// El alojamiento gratuito duerme el servicio sin visitas: esta consulta lo despierta y lo mantiene
// activo mientras alguien espera un procesamiento.
export const wakeApi = () => (API_URL ? fetch(`${API_URL}/health`).then(() => {}).catch(() => {}) : Promise.resolve())

export const computeVariables = (body) => request('/v1/variables', body)
export const trainModel = (body) => request('/v1/models', body)
export const listAccounts = () => request('/v1/users', undefined, 'GET')
export const createAccount = (body) => request('/v1/users', body)
export const updateAccount = (userId, body) => request(`/v1/users/${userId}`, body)
export const resetPassword = (userId, password) => request(`/v1/users/${userId}/password`, { password })
export const recordIncident = (body) => request('/v1/incidents', body)
export const resolveIncident = (id, resolution) => request(`/v1/incidents/${id}/resolve`, { resolution })
export const classesGeoJson = (modelId) => request(`/v1/models/${modelId}/geojson`, undefined, 'GET')
export const setModelPublished = (modelId, published) => request(`/v1/models/${modelId}/${published ? 'publish' : 'unpublish'}`)
export const explainCell = (modelId, point) => request(`/v1/models/${modelId}/explain`, point)
export const createImport = (body) => request('/v1/imports', body)
export const processImport = (versionId, objectPath) => request(`/v1/imports/${versionId}/process`, { object_path: objectPath })
export const normalizeVersion = (versionId) => request(`/v1/layer-versions/${versionId}/normalize`)
export const setPublished = (versionId, published) => request(`/v1/layer-versions/${versionId}/${published ? 'publish' : 'unpublish'}`)
