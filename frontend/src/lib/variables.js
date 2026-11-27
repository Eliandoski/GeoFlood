// Estados de los cálculos y escala de las variables.
export const RUN_STATUS = {
  queued: { label: 'En cola', tone: 'bg-sky text-sky-ink' },
  running: { label: 'Calculando', tone: 'bg-sky text-sky-ink' },
  succeeded: { label: 'Terminado', tone: 'bg-leaf text-leaf-ink' },
  failed: { label: 'No completado', tone: 'bg-rose text-rose-ink' }
}

export const VARIABLE_ORDER = ['elevacion', 'pendiente', 'twi', 'spi', 'ndvi', 'ndbi', 'dist_cauces', 'dens_drenaje', 'dist_vias', 'dens_vial']

export const isRunning = (run) => run?.status === 'queued' || run?.status === 'running'

const format = (value) => Number(value).toLocaleString('es-EC', { maximumFractionDigits: Math.abs(value) < 10 ? 2 : 0 })

// Marcas de la leyenda: mínimo, centro y máximo de la escala de color.
export function legendTicks({ low, high, clipped_above: above, clipped_below: below }) {
  return [`${below ? '≤ ' : ''}${format(low)}`, format((low + high) / 2), `${above ? '≥ ' : ''}${format(high)}`]
}
