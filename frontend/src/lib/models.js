// Textos y valores del módulo 3.
export const MODEL_STATUS = {
  queued: { label: 'En cola', tone: 'bg-sky text-sky-ink' },
  running: { label: 'Entrenando', tone: 'bg-sky text-sky-ink' },
  succeeded: { label: 'Terminado', tone: 'bg-leaf text-leaf-ink' },
  failed: { label: 'No completado', tone: 'bg-rose text-rose-ink' }
}

// Deben coincidir con los valores por defecto de la API.
export const MODEL_DEFAULTS = { vif_threshold: 5, block_size_m: 1000, buffer_m: 250, exclusion_m: 200, negative_ratio: 1, repetitions: 10, seed: 42 }

export const MODEL_PARAMETERS = [
  { key: 'vif_threshold', label: 'Umbral de VIF', min: 2, max: 50, step: 0.5, hint: 'Se retira la variable más redundante hasta que ninguna lo supere.' },
  { key: 'block_size_m', label: 'Lado de los bloques (m)', min: 500, max: 3000, step: 100, hint: 'Cada bloque pertenece a una sola de las cinco particiones.' },
  { key: 'buffer_m', label: 'Franja de separación (m)', min: 0, max: 1000, step: 50, hint: 'No se entrena a esta distancia de los bloques que se evalúan.' },
  { key: 'exclusion_m', label: 'Distancia mínima de las no inundadas (m)', min: 50, max: 1000, step: 50, hint: 'Respecto a cualquier registro de inundación.' },
  { key: 'negative_ratio', label: 'No inundadas por cada inundada', min: 1, max: 5, step: 1, hint: 'Cambia la escala de la probabilidad y el Brier de referencia.' },
  { key: 'repetitions', label: 'Repeticiones del sorteo', min: 1, max: 20, step: 1, hint: 'Muestra cuánto cambia el resultado según qué celdas se sortean.' },
  { key: 'seed', label: 'Semilla', min: 0, max: 1000000000, step: 1, hint: 'Con la misma semilla y entradas, el resultado se repite.' }
]

export const INPUT_ROLE = { flood_inventory: 'Inventario', waterways: 'Cauces (polígonos de agua)', water_mask: 'Máscara de agua' }

export function verdict(model) {
  if (model?.status !== 'succeeded') return null
  return model.summary?.target?.met
    ? { label: 'Cumple la meta', tone: 'bg-leaf text-leaf-ink' }
    : { label: 'No cumple la meta', tone: 'bg-rose text-rose-ink' }
}
