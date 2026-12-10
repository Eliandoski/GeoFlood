# GeoFlood-AI · Traspaso para continuar el desarrollo

Estado a **28 de noviembre de 2026**. Basta para retomar el proyecto en un chat nuevo. Antes de actuar, comprueba que el repositorio y la base siguen como aquí se describe.

**Mensaje sugerido para abrir el chat nuevo:**

> Lee `docs/traspaso.md` completo, revisa el repositorio y continúa con lo pendiente de `docs/hoja-de-ruta.md`.

---

## 1. El proyecto

Plataforma web y móvil para generar y publicar mapas de **susceptibilidad a inundaciones de toda la zona urbana de la ciudad de Esmeraldas, Ecuador**. Susceptibilidad no es predicción: no indica cuándo ocurrirá un evento.

- ERS (48 requisitos): `%USERPROFILE%\Downloads\GeoFlood_ERS_ISO_IEC_IEEE_29148_2018.pdf`. No está en el repositorio.
- Fuera de alcance: monitoreo en tiempo real, alertas oficiales automáticas, otros fenómenos, daños o pérdidas, simulación hidráulica y cobertura fuera de Esmeraldas.

**Estado:** los cinco módulos y lo transversal están en producción. **El modelo no está aceptado** (AUC-ROC 0,772; Brier 0,200; meta ≥ 0,92 y ≤ 0,10). Desde el 2026-12-09, por decisión del equipo, está publicado como preliminar (modelo 4) junto con cauces, red vial e inundaciones de la SGR. Requisitos: 32 cumplen, 13 parciales, 1 no cumple, 2 pendientes ([trazabilidad.md](trazabilidad.md)). Lo que falta: [hoja-de-ruta.md](hoja-de-ruta.md).

## 2. Reglas de trabajo

- Responder en español, con pasos concretos para lo que deba hacerse en paneles web.
- **Sin tarjeta de crédito:** proponer solo opciones gratuitas.
- La persona usuaria no debe necesitar instalar Python, Docker ni PostgreSQL. Las herramientas de verificación van en la carpeta temporal.
- **Preguntar antes** de aplicar migraciones o crear datos o cuentas en Supabase, con el alcance exacto, salvo que se autorice expresamente algo más amplio (el 28-11-2026 se autorizó «todo lo necesario» para completar el sistema en esa sesión). Ensayar siempre las migraciones en una transacción revertida.
- La **clave secreta** de Supabase solo vive en memoria o en Render. No imprimirla, guardarla en disco ni subirla.
- Eliminar las cuentas temporales y borrar solo datos de prueba propios. No alterar las capas reales.
- El CLI de Supabase también ve el proyecto **COMUNITY360**: no tocarlo.
- Commit y push solo si se piden. **Sin líneas de coautoría ni menciones de asistentes de IA.**
- No enviar nombres, correos ni datos del proyecto a servicios externos.
- El **DEM** no se sube a GitHub ni se comparte fuera del equipo.
- No ajustar parámetros del modelo para mejorar las métricas; cualquier variante se declara como análisis adicional.
- No publicar capas ni mapas sin confirmación: es visible para cualquiera y depende de las condiciones de cada fuente.

## 3. Producción

| Servicio | Dato |
|---|---|
| Visor y panel (Vercel, raíz `frontend/`) | <https://geoflood-esmeraldas.vercel.app> |
| API, worker, WMS y WFS (Render gratuito) | <https://geoflood-api-cup5.onrender.com> (`geoflood-api.onrender.com` es de un tercero) |
| Supabase | proyecto `hulhpvgkhwbatlmzwlof`, `ca-central-1` |
| Repositorio | privado, <https://github.com/Eliandoski/GeoFlood>, rama `main` |

- El navegador solo lee de la base; las escrituras pasan por funciones `SECURITY DEFINER` que ejecuta la API y vuelven a comprobar el permiso.
- Cada push a `main` publica en Vercel; Render publica cuando GitHub Actions termina en verde y cambió `backend/`.
- Render: 512 MB, 0,1 CPU, se duerme a los 15 minutos, un trabajo a la vez; si se reinicia a media tarea, se reintenta pasados 15 minutos. No hacer push mientras hay un cálculo en curso.

## 4. Código

| Ruta | Contenido |
|---|---|
| `backend/app/` | `main.py` (API), `accounts.py` (cuentas e incidentes), `ogc.py` (WMS/WFS), `explanations.py` (explicación y GeoJSON), `worker.py`, `features.py`, `training.py`, `products.py`, `jobs.py`, `supabase.py`, `auth.py`, `errors.py` |
| `backend/app/geo/` | `grid`, `raster`, `vector`, `terrain`, `spectral`, `variables`, `modeling`, `classify`, `explain`, `export` |
| `frontend/src/` | `pages/`, `components/`, `lib/`; `vercel.json` fija la CSP |
| `supabase/migrations/` | 10, **todas aplicadas**: no editarlas, añadir nuevas |
| `supabase/tests/` | 8 pruebas SQL que se revierten solas |
| `scripts/` | `datos/`, `respaldo/`, `verify/` |
| `datos/` | **Fuera de git:** datos reales, resultados y respaldos |

## 5. Verificación

218 pruebas del backend (94 %), 10 del frontend, 8 pruebas SQL, extremo a extremo 22/22 y verificación de aceptación en producción (cuentas, permisos, bitácora, publicación rechazada, exportación, latencias y web publicada).

- Comandos en el [README](../README.md) y respaldo en [operacion.md](operacion.md).
- En la sesión se usó, en su carpeta temporal, un entorno Python 3.12 creado con `uv` y el CLI `supabase@3.4.0` (la sesión iniciada queda en Windows). Si la carpeta ya no existe, hay que recrearlos. Los guiones de aceptación y de navegador simulado también estaban allí y no están en el repositorio.
- La API de administración de Supabase puede fallar de forma pasajera (502) al pedir las claves: esperar y reintentar.

## 6. Base de datos y datos

Capas reales importadas: área censal INEC (**cuadrícula de referencia**, 195 824 celdas), cauces y vías de OpenStreetMap, inundaciones SGR (123), DEM ALOS, Sentinel-2 2026-05-03 y máscara de agua SCL. Quedan además versiones de prueba o rechazadas de «Perímetro urbano de Esmeraldas»; **no publicar la v2** (cambiaría la cuadrícula). Ninguna capa publicada. Una cuenta real (administradora).

| Modelo | Id | Nota |
|---|---|---|
| 1 | `9df1da49-87c9-487d-b152-a187aa9738e0` | Anterior, sin clases ni SHAP |
| **2** | `e9c308a7-113f-460c-8ab1-3e646ae27fe3` | **Principal.** Usa el cálculo `d61516e4-1901-4f22-bead-cb340f50bef6` |
| 3 | `9a5f5067-8482-4ee1-bb83-5b7a2627ea03` | Análisis adicional sin variables viales |

Condiciones de uso: [fuentes-de-datos.md](fuentes-de-datos.md). El DEM es **solo para investigación**, sin distribución fuera del equipo: confirmar antes de publicar derivados. El área INEC no declara licencia.

Último respaldo: `datos/respaldos/2026-11-28_1118/` (24 tablas, 97 archivos, 59 MB). Resultados de aceptación: `datos/aceptacion_2026-11-28/`.

## 7. Trampas conocidas

- La CSP de `frontend/vercel.json` autoriza direcciones exactas.
- Las capas densas superan los tiempos de consulta: usar las funciones GeoJSON paginadas.
- Una segunda clave foránea en una tabla hija puede volver ambiguas las consultas de PostgREST (pasó con `model_shap`).
- `xmin` está reservado en PostgreSQL; las cuadrículas usan `min_x`…`max_y`.
- GDAL retiene el intérprete de Python mientras espera la red: un servidor de prueba debe ir en otro proceso.
- Tailwind elimina clases construidas dinámicamente.
- PowerShell 5.1 interpola `${…}` entre comillas dobles.
- `python -I` ignora `PYTHONIOENCODING`: usar `-X utf8`.
- Earth Search: `sentinel-2-c1-l2a` incluye el desfase +1000; `sentinel-2-l2a` ya lo resta.
- El INAMHI solo entrega series desde su propio visor: no rodear esa restricción.
