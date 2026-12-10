// Los seis módulos de la ERS: los usan la portada pública y el menú del panel técnico.
export const MODULES = [
  {
    number: 1, name: 'Datos geoespaciales', plain: 'Reunimos el relieve, imágenes de satélite, ríos, calles y los registros de inundaciones.',
    detail: 'Importación y validación de capas, y reproyección a una cuadrícula común de 12,5 m.',
    links: [['/tecnico', 'Capas'], ['/tecnico/importar', 'Importar', 'layers.import']], match: ['/tecnico/importar', '/tecnico/capas']
  },
  {
    number: 2, name: 'Variables geoespaciales', plain: 'Calculamos cómo es cada pedazo de la ciudad: pendiente, cercanía al río, vegetación y construcción.',
    detail: 'TWI, SPI, NDVI, NDBI, distancias y densidades.',
    links: [['/tecnico/variables', 'Cálculo de variables']], match: ['/tecnico/variables']
  },
  {
    number: 3, name: 'Análisis predictivo', plain: 'Un modelo aprende qué tienen en común los lugares donde ya hubo inundaciones.',
    detail: 'Control de redundancia (VIF), LightGBM y validación en cinco grupos de zonas separadas.',
    links: [['/tecnico/modelos', 'Entrenamiento y métricas']], match: ['/tecnico/modelos']
  },
  {
    number: 4, name: 'Mapas de susceptibilidad', plain: 'Con eso, cada zona queda en uno de cinco niveles, de muy baja a muy alta.',
    detail: 'Mapa de probabilidad, clases por cortes naturales (Jenks) y explicación SHAP.',
    links: [['/tecnico/mapas', 'Mapas generados']], match: ['/tecnico/mapas']
  },
  {
    number: 5, name: 'Visualización y exportación', plain: 'El resultado se consulta en este visor y los técnicos pueden descargarlo.',
    detail: 'Visor web y móvil, reporte, GeoTIFF, GeoJSON y servicios WMS/WFS.',
    links: [['/tecnico/publicacion', 'Publicación y descargas']], match: ['/tecnico/publicacion']
  },
  {
    number: 6, name: 'Administración y usuarios', plain: 'Solo personas autorizadas cambian datos o publican, y cada cambio queda registrado.',
    detail: 'Cuentas, autenticación, roles y bitácora de operaciones.',
    links: [['/tecnico/cuenta', 'Mi cuenta'], ['/tecnico/cuentas', 'Cuentas y roles', 'users.manage'], ['/tecnico/bitacora', 'Bitácora', 'audit.read']], match: ['/tecnico/cuenta', '/tecnico/bitacora']
  }
]

/** Módulo al que pertenece una ruta del panel. La lista de capas (/tecnico) es del módulo 1. */
export function moduleOf(pathname) {
  if (pathname === '/tecnico') return 1
  // La coincidencia más larga gana: «/tecnico/cuentas» también empieza por «/tecnico/cuenta».
  return MODULES.find((m) => m.match.some((prefix) => pathname.startsWith(prefix)))?.number
}
