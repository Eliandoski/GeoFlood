// Textos de administración.
export const ROLES = [
  ['admin', 'Administrador del sistema', 'Cuentas, publicación y todo lo demás.'],
  ['data_admin', 'Administrador de datos geoespaciales', 'Capas, modelos, publicación y bitácora.'],
  ['analyst', 'Analista SIG / hidrólogo', 'Importa, calcula y entrena.'],
  ['risk_manager', 'Gestor municipal de riesgos', 'Consulta.'],
  ['planner', 'Planificador urbano', 'Consulta.']
]

export const ROLE_NAME = Object.fromEntries(ROLES.map(([code, name]) => [code, name]))

export const MIN_PASSWORD = 10

// Sin caracteres que se confunden al dictarlos (0 y O, 1, l e I).
const ALPHABET = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
export function randomPassword(length = 16) {
  // Se descartan los valores del final del rango para que todos los caracteres sean igual de probables.
  const limit = Math.floor(256 / ALPHABET.length) * ALPHABET.length
  let result = ''
  while (result.length < length) {
    for (const byte of crypto.getRandomValues(new Uint8Array(length * 2))) {
      if (byte < limit && result.length < length) result += ALPHABET[byte % ALPHABET.length]
    }
  }
  return result
}

export const ACTIONS = {
  'layer_version.created': 'Capa registrada',
  'layer_version.validated': 'Capa validada',
  'layer_version.rejected': 'Capa rechazada',
  'layer_version.normalized': 'Capa normalizada',
  'layer_version.published': 'Capa publicada',
  'layer_version.unpublished': 'Capa retirada del visor',
  'job.requested': 'Procesamiento solicitado',
  'job.failed': 'Procesamiento fallido',
  'variables.requested': 'Cálculo de variables solicitado',
  'variables.computed': 'Variables calculadas',
  'variables.failed': 'Cálculo de variables fallido',
  'model.requested': 'Entrenamiento solicitado',
  'model.trained': 'Modelo entrenado',
  'model.failed': 'Entrenamiento fallido',
  'model.published': 'Modelo publicado',
  'model.unpublished': 'Modelo retirado del visor',
  'role.granted': 'Rol asignado',
  'role.revoked': 'Rol retirado',
  'account.created': 'Cuenta creada',
  'account.updated': 'Cuenta modificada',
  'account.password_reset': 'Contraseña restablecida',
  'incident.recorded': 'Incidente o cambio registrado',
  'incident.resolved': 'Incidente o cambio cerrado'
}

export const AUDIT_FILTERS = [
  ['', 'Todo'], ['layer_version.', 'Capas'], ['variables.', 'Variables'], ['model.', 'Modelos'], ['account.', 'Cuentas'], ['incident.', 'Incidentes']
]

export const SEVERITY = { low: ['Baja', 'bg-sky text-sky-ink'], medium: ['Media', 'bg-sand text-sand-ink'], high: ['Alta', 'bg-rose text-rose-ink'] }
export const INCIDENT_KIND = { incident: 'Incidente', change: 'Cambio operativo' }
