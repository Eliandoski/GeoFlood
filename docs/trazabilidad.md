# Trazabilidad y aceptación

Fecha: 28 de noviembre de 2026. Base: ERS ISO/IEC/IEEE 29148:2018 de GeoFlood-AI (48 requisitos, casos CP-001 a CP-048).

Es la **verificación hecha por el desarrollo**. La aceptación formal con las partes interesadas no se ha realizado.

| Resultado | Requisitos |
|---|---:|
| Cumple | 32 |
| Parcial | 13 |
| No cumple | 1 |
| Pendiente (depende de personas o del periodo de medición) | 2 |

**Evidencias:** **U** 239 pruebas del backend y 10 del frontend · **S** 8 pruebas SQL en el proyecto (revertidas) · **E** 22 de 22 verificaciones en navegador con API y worker locales sobre el Supabase real (módulos 1, 2 y accesos) · **P** verificación en producción · **N** navegador con respuestas simuladas.

## Interfaces

| Caso | Requisito | Resultado | Evidencia y límites |
|---|---|---|---|
| CP-001 | RIE-UI-001 Visor SIG | Parcial | Mapa, leyenda de cinco clases, filtros, fecha (N; filtro P en el panel). Desde el 2026-12-09 hay un mapa publicado, **preliminar**: el modelo no está aceptado |
| CP-002 | RIE-UI-002 Gráficos SHAP | Cumple | P: importancia, efecto por valor y explicación por punto |
| CP-003 | RIE-UI-003 Errores | Cumple | U, E: un fallo no deja resultados incompletos |
| CP-046 | RIE-UI-004 Móvil | Cumple | E, P a 360-390 px sin desplazamiento horizontal |
| CP-004 | RIE-HW-001 Equipos cliente | Parcial | Solo Microsoft Edge, con pantalla móvil simulada. Falta probar en teléfonos y otros navegadores |
| CP-005 | RIE-SW-001 Identidad OIDC | Parcial | Tokens válidos e inválidos probados (U, E, P) con Supabase Auth; **no hay proveedor OAuth2/OIDC externo** |
| CP-006 | RIE-SW-002 Formatos y WMS/WFS | Cumple | Importa GeoTIFF, GeoJSON y GeoPackage; WMS y WFS abiertos con GDAL (U). No probado en QGIS; en producción sirven el mapa preliminar y tres capas (2026-12-09) |
| CP-007 | RIE-CM-001 HTTPS | Cumple | P: Vercel, Render y Supabase |

## Funcionales

| Caso | Requisito | Resultado | Evidencia y límites |
|---|---|---|---|
| CP-008 | RF-001 Ingesta ráster | Parcial | DEM ALOS y Sentinel-2 reales (P). **Sin probar Sentinel-1 ni precipitación reales** |
| CP-009 | RF-002 Ingesta vectorial | Cumple | Inventario, vías y cauces reales (P). El límite urbano oficial sigue sin obtenerse |
| CP-010 | RF-003 Normalización 12,5 m | Cumple | U, E, `check_outputs.py` |
| CP-011 | RF-004 Versionado | Cumple | U, S, E |
| CP-012 | RF-005 Variables derivadas | Parcial | 10 variables en producción y contrastes con datos reales. **Falta la comparación con QGIS o SAGA** |
| CP-013 | RF-006 VIF | Cumple | U con variables colineales; P (excluye NDBI) |
| CP-014 | RF-007 LightGBM, 5 particiones | Cumple | U comprueba que no se entrena con celdas de los bloques evaluados ni de su franja; P |
| CP-015 | RF-008 Probabilidades | Cumple | U, P: valores de 0 a 1 solo en celdas válidas |
| CP-016 | RF-009 Jenks | Cumple | U contra búsqueda exhaustiva; P: cinco clases y sus cortes |
| CP-017 | RF-010 SHAP | Cumple | U y cada ejecución: coincide con el cálculo directo y suma la puntuación del modelo |
| CP-018 | RF-011 Publicación | Parcial | Reglas (S), API y visor (N). Mapa real publicado el 2026-12-09 (modelo 4) y comprobado sin cuenta en la web, WMS y WFS. Es **preliminar**: el modelo no está aceptado y se publica así por decisión del equipo |
| CP-019 | RF-012 Exportación | Cumple | P: GeoTIFF, GeoJSON (26,19 km², igual que el mapa) y reporte en PDF con fecha, área y versión |
| CP-020 | RF-013 Autorización | Cumple | U, S, E, P (positivos y negativos) |
| CP-021 | RF-014 Auditoría | Cumple | S, P: autor, fecha y operación; consulta en el panel |
| CP-044 | RF-015 Autenticación | Parcial | Ingreso y cierre con credenciales válidas e inválidas (E, P); **sin proveedor OIDC externo** |
| CP-045 | RF-016 Cuentas | Cumple | P: crear, cambiar roles, desactivar, reactivar y restablecer; historial conservado |

## Usabilidad, rendimiento y datos

| Caso | Requisito | Resultado | Evidencia y límites |
|---|---|---|---|
| CP-022 | RNF-USA-001 Tareas ≥ 90 % | Pendiente | Requiere prueba con analistas y un protocolo aprobado |
| CP-023 | RNF-USA-002 Interpretación | Cumple | Avisos en visor, modelo y reporte |
| CP-024 | RNF-REN-001 Consulta < 1,5 s | Parcial | Percentil 95 de 0,10 a 0,52 s (tabla abajo), un solo cliente y servicio despierto. **Falta acordar la carga.** Tras 15 minutos sin visitas la primera solicitud tarda cerca de 1 min; preparar el GeoJSON de todo el mapa tarda unos 40 s |
| CP-025 | RNF-REN-002 Proceso < 15 min | Cumple | Render: variables 117-127 s; modelo con clases y SHAP 108-120 s |
| CP-026 | RNF-BDD-001 Integridad | Cumple | Claves y restricciones (S) |
| CP-027 | RNF-BDD-002 PostGIS y objetos | Cumple | Geometrías con GiST; rásteres y modelos en Storage |
| CP-028 | RNF-BDD-003 Metadatos | Cumple | CRS, resolución, extensión, origen y versión |
| CP-047 | RNF-BDD-004 Respaldo | Parcial | Respaldo de 24 tablas y 97 archivos; restauración de ensayo sin diferencias. **No se ha restaurado en un segundo proyecto** |

Latencias medidas el 28-11-2026 (20 repeticiones desde el equipo de desarrollo):

| Consulta | Mediana | Percentil 95 | Máximo |
|---|---:|---:|---:|
| Geometría del perímetro | 0,130 s | 0,139 s | 0,167 s |
| Red vial, una página de 2 000 líneas | 0,171 s | 0,184 s | 0,542 s |
| Imagen del mapa de clases | 0,033 s | 0,106 s | 0,521 s |
| Capas publicadas (sin cuenta) | 0,147 s | 0,170 s | 0,171 s |
| WMS GetCapabilities | 0,317 s | 0,438 s | 0,615 s |
| Explicar un punto | 0,407 s | 0,515 s | 0,631 s |

No se midió WMS GetMap en producción (no hay nada publicado).

## Restricciones, calidad y otros

| Caso | Requisito | Resultado | Evidencia y límites |
|---|---|---|---|
| CP-029 | RNF-RES-001 Stack (deseable) | Cumple | Desviación: SHAP con el TreeSHAP de LightGBM, sin la librería `shap` |
| CP-030 | RNF-RES-002 Contenedores | Cumple | Imagen con versiones fijadas y comprobadas al construir |
| CP-031 | RNF-RES-003 Interoperabilidad | Parcial | WMS 1.3.0/1.1.1 y WFS 2.0 básicos, GeoPackage. `GetFeatureInfo` en WMS (texto y JSON, probado con respuestas simuladas); sin filtros OGC; no se pasó una batería de conformidad |
| CP-032 | RNF-CAL-001 100 % de RF | Parcial | RF-001, 005, 011 y 015 incompletos |
| CP-033 | RNF-CAL-002 AUC ≥ 0,92, Brier ≤ 0,10 | **No cumple** | Sobre el límite PUGS 2024: AUC-ROC **0,772**, Brier **0,200** (referencia sin información: 0,25); sobre el área censal fue 0,652 y 0,256, [no comparable](limite-urbano.md#la-subida-no-demuestra-un-modelo-mejor). El sistema lo marca como no aceptado y, si se publica, lo muestra como preliminar (cambio de regla del 2026-12-09, decisión del equipo; antes no permitía publicarlo) |
| CP-034 | RNF-CAL-003 Sin fuga | Cumple | U, P |
| CP-035 | RNF-CAL-004 Disponibilidad ≥ 99,5 % | Pendiente | No medida; el plan gratuito no la garantiza |
| CP-036 | RNF-CAL-005 JWT y RBAC | Cumple | U, S, E, P |
| CP-037 | RNF-CAL-006 Cobertura ≥ 80 % | Cumple | 94 % del backend. El frontend no mide cobertura |
| CP-038 | RNF-CAL-007 Reproducibilidad | Parcial | Semilla, entradas, hiperparámetros, datos y modelos guardados; mismos resultados en Windows y en Render. [Registro de experimentos](operacion.md) (`GET /v1/experiments`, JSON y CSV); **sin DVC ni MLflow** |
| CP-039 | RNF-CAL-008 Portabilidad | Parcial | Un mismo `Dockerfile` en pruebas y producción, pero cada entorno construye su imagen; Cloud Run sin probar |
| CP-040 | RNF-OTR-001 Español | Cumple | Interfaz, reportes, errores de la API y causas de geometrías |
| CP-041 | RNF-OTR-002 Actualización | Cumple | Se recalcularon variables y se entrenó un modelo nuevo sobre las capas vigentes |
| CP-042 | RNF-OTR-003 Incidentes | Cumple | Registro y cierre en el panel (P) |
| CP-043 | RNF-OTR-004 Licencias | Cumple | Obligatorias al importar y al publicar. El sistema no juzga si autorizan la publicación |
| CP-048 | RNF-OTR-005 Datos personales | Cumple | El público no recibe cuentas ni identificadores; acceso no autorizado rechazado |

## Decisiones que la ERS dejaba abiertas

Validar con las partes interesadas:

| Tema | Decisión adoptada |
|---|---|
| Delimitación | Perímetro urbano completo (hoy, área censal del INEC) |
| CRS de la cuadrícula | EPSG:32617 |
| Remuestreo | Tabla en [datos geoespaciales](datos-geoespaciales.md) |
| Quién publica | `admin` y `data_admin` |
| Modelo | No inundadas a más de 200 m, 1:1, 10 sorteos; bloques de 1 km, franja de 250 m; VIF 5; agua excluida; sin precipitación |
| Publicación | Solo modelos que cumplan la meta |
| Autenticación | Supabase Auth |
| Límite de archivo | 25 MB en Render gratuito |
| Alojamiento | **Render en lugar de Google Cloud Run** (sin cuenta de facturación) |
| Respaldo | Manual; frecuencia y retención por acordar ([operación](operacion.md)) |
