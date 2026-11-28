# GeoFlood-AI · Traspaso para continuar el desarrollo

Estado a **28 de noviembre de 2026**. Este documento basta para retomar el proyecto en un chat nuevo. Antes de actuar, comprueba que el repositorio y la base siguen como aquí se describe.

**Mensaje sugerido para abrir el chat nuevo:**

> Lee `docs/traspaso.md` completo, revisa el repositorio y continúa donde quedó el módulo 3 (sección 8.2). Respeta las decisiones de la sección 8.1.

---

## 1. El proyecto

Plataforma web y móvil para generar y publicar mapas de **susceptibilidad a inundaciones de toda la zona urbana de la ciudad de Esmeraldas, Ecuador**. Si la ERS habla de «piloto», se aplica al perímetro urbano completo.

- ERS (17 páginas, 48 requisitos, ISO/IEC/IEEE 29148:2018): `%USERPROFILE%\Downloads\GeoFlood_ERS_ISO_IEC_IEEE_29148_2018.pdf`. No está en el repositorio.
- Fuera de alcance: monitoreo en tiempo real, alertas oficiales automáticas, otros fenómenos, pérdidas económicas o daños, simulación hidráulica y cobertura fuera de Esmeraldas.
- Susceptibilidad **no** es predicción: no indica cuándo ocurrirá un evento.

| Módulo | Contenido | Estado |
|---|---|---|
| 1. Datos geoespaciales | Ingesta, validación, normalización, versiones | **En producción** |
| 2. Variables | TWI, SPI, NDVI, NDBI, distancias, densidades, elevación, pendiente | **En producción**; falta contrastar con QGIS o SAGA |
| 3. Análisis predictivo | VIF, LightGBM con 5 bloques espaciales, inferencia | **En producción**; no alcanza la meta |
| 4. Mapas y explicación | Probabilidad continua, 5 clases Jenks, SHAP | **En producción** (sobre un modelo no aceptado) |
| 5. Visor y exportación | Publicar mapas, filtros, reportes, GeoTIFF/GeoJSON | Parcial: solo capas vectoriales |
| Transversal | Acceso, roles, auditoría, cuentas | Parcial |

El sistema **todavía no genera mapas de susceptibilidad**.

## 2. Reglas de trabajo

Restricciones de la persona usuaria y prácticas acordadas:

- Responder en español, con pasos concretos para lo que deba hacer en paneles web.
- **No tiene tarjeta de crédito:** proponer solo opciones gratuitas sin tarjeta.
- No debe necesitar instalar Python, Docker ni PostgreSQL. Las herramientas de verificación van en la carpeta temporal.
- **Preguntar antes** de aplicar migraciones o crear datos o cuentas en Supabase, con el alcance exacto. Cada autorización vale solo para ese alcance. Ensayar las migraciones en una transacción revertida.
- La **clave secreta** de Supabase solo vive en memoria o en el entorno de Render. No imprimirla, guardarla, subirla ni ponerla en Vercel.
- Eliminar las cuentas temporales y borrar únicamente datos de prueba propios. No alterar las capas reales.
- El CLI de Supabase también ve el proyecto **COMUNITY360**: no tocarlo.
- Commit y push solo si se piden (normalmente los hace la persona usuaria).
- Los commits no llevan líneas de coautoría ni mencionan asistentes de IA.
- No enviar nombres, correos ni datos del proyecto a servicios externos; usar un identificador genérico en las descargas.
- El **DEM** no se sube a GitHub ni se comparte fuera del equipo (ver sección 7).

## 3. Producción y arquitectura

| Servicio | Dato |
|---|---|
| Visor (Vercel, raíz `frontend/`) | <https://geoflood-esmeraldas.vercel.app> |
| API y procesamiento (Render gratuito) | <https://geoflood-api-cup5.onrender.com> (`geoflood-api.onrender.com` es de un tercero) |
| Supabase | proyecto `hulhpvgkhwbatlmzwlof`, región `ca-central-1` |
| Repositorio | privado, <https://github.com/Eliandoski/GeoFlood>, rama `main` |

```
Navegador (React + Vite + Tailwind + Leaflet)
 ├─ sesión ─────────────► Supabase Auth
 ├─ registra y pide ────► API FastAPI (Render) ─► cola en el mismo contenedor ─► worker
 ├─ sube el archivo ────► Supabase Storage privado (bucket geodata)                │
 └─ lee estado y mapas ◄─ PostgreSQL + PostGIS con RLS ◄────────────────────────────┘
```

- El navegador **solo lee** la base. Las escrituras pasan por funciones SQL `SECURITY DEFINER` que ejecuta el backend y vuelven a comprobar el permiso.
- Roles: `admin`, `data_admin`, `analyst`, `risk_manager`, `planner`. Permisos: `layers.read/import/process/publish`, `users.manage`, `audit.read`. Publican `admin` y `data_admin`. Roles por SQL: `grant_role(correo, rol)`, `revoke_role`.
- Registro público desactivado. Hay una cuenta, con rol `admin`.
- Cloud Run (diseño inicial) se descartó por exigir facturación; `deploy/deploy-cloudrun.sh` queda sin usar ni probar. `JOB_RUNNER` elige `local` o `cloudrun`.
- Despliegue: cada push a `main` publica en Vercel; Render publica cuando GitHub Actions termina en verde. `SUPABASE_SECRET_KEY` se configuró a mano en Render; el resto está en `render.yaml`.
- Vercel usa `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` y `VITE_API_URL`.
- Render gratuito: 512 MB, 0,1 CPU, se duerme a los 15 minutos, un trabajo a la vez. Límites: 25 MB por archivo, 15 000 entidades, 10 millones de valores ráster, 4 millones de celdas.

## 4. Lo que se hizo

### Base y módulo 1

- Repositorio creado desde cero, reutilizando el sistema visual de *Alertas Esmeraldas*.
- Importación de 7 categorías: perímetro, inventario, cauces, red vial (vector: GeoJSON, GeoPackage, Shapefile ZIP); elevación, satélite, precipitación (GeoTIFF).
- Validación estricta sin corregir geometrías; subida directa a Storage por TUS en una ruta autorizada.
- Cuadrícula común EPSG:32617 de 12,5 m que cubre todo el perímetro; remuestreo según el tipo; NoData preservado.
- Versiones y trazabilidad (fuente, fecha, condiciones de uso, CRS, cobertura, SHA-256, versiones de GDAL/PROJ/GEOS).
- Estados, errores y avisos en el panel; visor público sin cuenta que muestra solo capas publicadas; el material de prueba no puede publicarse.
- Despliegue en Supabase, Vercel y Render; CI en GitHub Actions; imagen Docker con versiones fijadas.
- Ajustes surgidos del uso: categoría obligatoria al importar, condiciones de uso obligatorias para datos reales, geometrías paginadas y corrección de uniones en las teselas del mapa.

### Módulo 2

- 10 variables sobre la cuadrícula de referencia: `elevacion`, `pendiente`, `twi`, `spi`, `ndvi`, `ndbi`, `dist_cauces`, `dens_drenaje`, `dist_vias`, `dens_vial`.
- Hidrología desde el DEM original con margen de hasta 10 km (relleno por inundación prioritaria, flujo múltiple, 30 m por defecto).
- Cada cálculo registra entradas, parámetros, estadísticas, avisos, GeoTIFF y vista PNG. Pantallas **Variables** y detalle de cálculo.
- Endpoint `POST /v1/variables`; métodos en [datos-geoespaciales.md](datos-geoespaciales.md).

### Datos reales

Perímetro censal INEC, vías y cauces de OpenStreetMap, inventario de inundaciones SGR, DEM ALOS PALSAR y Sentinel-2. Están importados y el cálculo completo se ejecutó en producción.

## 5. Mapa del repositorio

| Ruta | Contenido |
|---|---|
| `backend/app/` | `main.py` (API), `auth.py`, `worker.py` (importaciones), `features.py` (variables), `jobs.py` (cola), `supabase.py`, `config.py`, `schemas.py`, `versions.py` |
| `backend/app/geo/` | `common`, `grid`, `raster`, `vector`, `terrain`, `spectral`, `variables` |
| `backend/tests/` | Pruebas; `conftest.py` tiene una pasarela simulada |
| `frontend/src/` | `pages/`, `components/`, `lib/`, `state/AuthContext.jsx`; `vercel.json` fija la CSP |
| `supabase/migrations/` (7) | `…260001` acceso, `…260002` datos, `…270001` GeoJSON paginado, `…270002` y `…270003` variables (**las 5 aplicadas:** no editarlas); `…280001` modelos y `…280002` clases y SHAP (**aplicadas** el 28-11-2026) |
| `supabase/tests/` | Pruebas SQL que se revierten solas |
| `scripts/datos/` | Descarga del área INEC, OpenStreetMap e inventario |
| `scripts/verify/` | Extremo a extremo (`e2e.mjs`, `serve.mjs`, `check_outputs.py`, `visor.mjs`) |
| `samples/` | Archivos sintéticos `PRUEBA_*` y el trazo a mano |
| `docs/` | Datos, fuentes, trazabilidad, hoja de ruta y este traspaso |
| `datos/` | **Fuera de git.** Datos reales y resultados: hacer copia de respaldo |

Stack: Python 3.12, FastAPI, Rasterio, pyogrio, pyproj, Shapely, GeoPandas, NumPy; React 18, Vite 7, Tailwind 3.4, react-leaflet 4, supabase-js; Postgres 17 con PostGIS en el esquema `extensions`.

## 6. Verificación ejecutada

| Comprobación | Resultado |
|---|---|
| Pruebas del backend | 149, cobertura 93 % |
| Pruebas del frontend | 6 |
| Extremo a extremo en navegador (API y worker locales, Supabase real) | 22 de 22 (módulos 1 y 2; aún no cubre el 3 ni el 4) |
| Reglas SQL (acceso, rendimiento, variables, modelos, mapas) | Pasan |
| Modelo en Render | 72 s, mismas métricas que en local |
| Variables en Render | 10 en 127 s sobre 195 824 celdas, mismas medianas que en local |
| TWI contra cauces OSM | 92 % del 2 % más alto a menos de 50 m (23 % al azar) |
| NDVI | Mediana −0,47 en polígonos de río y 0,36 fuera |

**Sin hacer:** ningún caso de aceptación de la ERS (CP-001 a CP-048) se ha ejecutado formalmente. No se ha publicado ninguna capa real.

### Cómo volver a verificar

- Comandos: sección *Verificación* del [README](../README.md).
- En Windows no hay Docker, `gh` ni `psql`. Se usaron, en la carpeta temporal de la sesión, un entorno Python 3.12 creado con `uv` y el CLI `supabase@3.4.0` (la sesión iniciada queda en Windows). Esa carpeta puede haber desaparecido: recrearlos.
- Para el extremo a extremo, compilar el frontend con `VITE_API_URL=http://127.0.0.1:8000`. Crea cuentas y datos temporales en la base real: **pedir autorización**.
- La clave secreta se obtiene con `supabase projects api-keys --project-ref … --reveal`, solo a una variable en memoria; revisar después que no quede en registros.

## 7. Estado de la base y de los datos

13 versiones de capa, ninguna publicada (el visor público está vacío). La última comprobación (28-11-2026) halló 74 archivos registrados para 74 objetos (42 MB) y ningún trabajo pendiente.

| Capa | Estado | Nota |
|---|---|---|
| **Área urbana censal INEC 2022** v1 | válida | **Cuadrícula de referencia:** 30,14 km², 784 × 955, 195 824 celdas |
| Cauces OpenStreetMap v1 | válida | 82 entidades |
| Red vial OpenStreetMap v1 | válida | 4 025 líneas |
| Inundaciones registradas SGR v1 | válida | 123 puntos |
| DEM ALOS PALSAR 12,5 m v1 | válida, normalizada | cobertura 100 % |
| Sentinel-2 L2A 2026-05-03 v1 | válida, normalizada | cobertura 99,87 % |
| Agua Sentinel-2 SCL 2026-05-03 v1 | válida | máscara de agua para el modelo |
| Perímetro de prueba v1 | válida, de prueba | sintético |
| Perímetro urbano de Esmeraldas v1 | válida, de prueba | trazo a mano, 50 km² |
| Perímetro urbano de Esmeraldas v2 | válida | área INEC con la fuente mal registrada: **no publicar** |
| Perímetro urbano de Esmeraldas v3 a v5 | rechazadas | se cargaron otras capas como perímetro |

La referencia se elige así: perímetro real antes que de prueba, publicado antes que no publicado y, después, el más reciente. **Publicar la v2 o importar otro perímetro cambia la cuadrícula** y obliga a renormalizar y recalcular.

Cálculos (`analysis_runs`):

| Id | Contenido |
|---|---|
| `d61516e4-1901-4f22-bead-cb340f50bef6` | **Las 10 variables**, R = 500 m, hidrología 30 m. Base para el módulo 3 |
| `f4f13309-fa16-4424-b123-f70a066764b4` | Solo vectoriales, R = 250 m |
| `b44535fa-af17-4ebe-a7b5-ec6539b3d115` | Solo vectoriales, R = 500 m |

Modelos (`models`), entrenados en Render con el cálculo `d61516e4`; **ninguno aceptado**: `e9c308a7-113f-460c-8ab1-3e646ae27fe3` (con clases y SHAP; copia en `datos/modelo4_2026-11-28/`) y `9df1da49-87c9-487d-b152-a187aa9738e0` (anterior, sin ellas).

Medianas del cálculo completo: elevación 32,2 m · pendiente 2,65° · TWI 8,10 · SPI 16,7 · NDVI 0,279 · NDBI −0,005 · distancia a cauces 238 m · a vías 22 m · drenaje 0,66 km/km² · vial 14,8 km/km². Avisos: 10,2 % de celdas con la cuenca en el borde del DEM (TWI y SPI quizá subestimados); 6,5 % (distancia) y 5,9 % (densidad) afectadas por el borde de los datos de cauces.

Radio de densidad: con 250 m el 61,2 % de las celdas queda con drenaje cero (38,4 % con 500 m); correlación de Spearman entre ambos 0,81 (drenaje) y 0,92 (vial). Se recomendó mantener 500 m y decidir con VIF y validación espacial.

### Condiciones de uso (detalle en [fuentes-de-datos.md](fuentes-de-datos.md))

| Dato | Condición |
|---|---|
| DEM ALOS (escena de 2010, alturas elipsoidales, SRTM remuestreado) | **Solo investigación**, sin uso comercial de datos ni derivados, sin distribución fuera del equipo. © JAXA/METI, procesado por ASF. Confirmar con el docente si permite alojarlo en la nube y **publicar mapas derivados**; alternativa: Copernicus DEM 30 m |
| Área INEC | No es el límite municipal; el archivo no declara licencia: revisar antes de publicar |
| OpenStreetMap | ODbL 1.0, con atribución |
| Inventario SGR (2010 a julio 2023) | Público, citar la fuente |
| Sentinel-2 (una sola fecha) | Abierto, atribuir a Copernicus |
| Zenodo 4662886 (4 967 registros) | Acceso restringido; su acuerdo **prohíbe cargarlo en SIG en línea** |
| Susceptibilidad SNGRE 2019 | CC BY-NC-SA; solo para comparar, no como etiquetas |

## 8. Lo que falta

### 8.1 Decisiones antes del módulo 3

Decididas por la persona usuaria el 28-11-2026, antes de ver métricas:

1. **Celdas no inundadas:** a más de 200 m de todo registro, en proporción 1:1, repitiendo el sorteo 10 veces.
2. **Agua:** excluir la unión de la clase 6 de la capa SCL de Sentinel-2 y los polígonos de río de OpenStreetMap.
3. **VIF:** umbral 5 por defecto, configurable. En el diagnóstico solo excluye NDBI (9,2).

4. **Precipitación:** entrenar sin ella y declararlo (confirmado el 28-11-2026). Pedir las series al INAMHI en paralelo ([fuentes-de-datos.md](fuentes-de-datos.md), sección 6).

Fijado antes de ver métricas: bloques de 1 km, franja de 250 m, semilla 42, hiperparámetros fijos. **No cambiarlos para mejorar el resultado**; cualquier variante debe declararse como análisis adicional.

Diagnóstico sobre la cuadrícula INEC: 83 registros en **75 celdas distintas** (65 lugares a 100 m o más; 7 posibles duplicados; 33 de 2023), ninguno sobre agua; agua en 28 080 celdas (14,3 %).

### 8.2 Módulo 3 (RF-006 a RF-008)

Hecho: `geo/modeling.py`, `training.py`, `POST /v1/models`, migración `202611280001_modelos.sql` (tablas `models`, `model_inputs`, `model_variables`, `model_metrics`, `model_assets`, `maps`; categoría `water_mask`), prueba `reglas_modelos.sql`, pantallas **Modelo** y su detalle, LightGBM 4.7.0 y `libgomp1`. Método en [datos-geoespaciales.md](datos-geoespaciales.md). Verificado: 129 pruebas del backend (92 %), 6 del frontend, pantallas en navegador con respuestas simuladas y ejecución completa local con datos reales.

**Resultado:** AUC-ROC 0,652 y Brier 0,256 (referencia 0,25). **No cumple RNF-CAL-002** y el sistema lo marca como no aceptado.

Desplegado el 28-11-2026 (commit `39e5b10`): migración aplicada, máscara de agua importada y modelo entrenado en Render.

Falta:

1. Ampliar `e2e.mjs` con un inventario y una máscara sintéticos.
2. Revisar la pantalla del modelo con una cuenta real en producción.

Para mejorar el modelo (decisión del equipo): más y mejores registros de la SGR, revisión de los puntos con quien conozca los barrios, datos de drenaje urbano y precipitación.

### 8.3 Módulo 4 (RF-009, RF-010, RIE-UI-002)

Hecho: `geo/classify.py`, `geo/explain.py`, `products.py`, `explanations.py`, `POST /v1/models/{id}/explain`, migración `202611280002_mapas_explicacion.sql` (tabla `model_shap`, mapa `classes` con cortes, archivo `contributions`), prueba `reglas_mapas.sql` y las vistas en el detalle del modelo. Método y resultados en [datos-geoespaciales.md](datos-geoespaciales.md). Verificado: 149 pruebas del backend (93 %), 6 del frontend, ejecución local con datos reales y navegador con respuestas simuladas.

Desplegado el 28-11-2026: migración aplicada, modelo nuevo en Render (111 s) y consulta por punto probada en la API y en la web. Falta ampliar `e2e.mjs` y probar en la web publicada un toque en el mapa que caiga dentro del área (solo se probó escribiendo coordenadas).

Para decidir: la importancia de las variables viales sugiere sesgo de reporte. Se puede entrenar sin ellas como **análisis adicional declarado**, sin sustituir el resultado principal.

### 8.4 Módulo 5 y requisitos transversales

| Requisito | Falta |
|---|---|
| RF-011, RIE-UI-001 | Publicar mapas con filtros por clase, leyenda de cinco clases y fecha de generación. Hoy el visor público solo muestra vectores: hay que diseñar la entrega del ráster |
| RF-012 | Exportar GeoTIFF y GeoJSON; reportes con fecha, área y versión del modelo |
| RNF-USA-002 | Limitaciones visibles junto a cada mapa |
| RIE-SW-002, RNF-RES-003 | WMS y WFS (evaluar opciones que quepan en un plan gratuito) |
| RF-014 | Pantalla de bitácora; auditar cambios de modelos |
| RF-015, RIE-SW-001 | La ERS pide un proveedor OAuth2/OIDC; hoy es Supabase Auth |
| RF-016 | Pantalla para crear, modificar y desactivar cuentas |
| RNF-BDD-001 a 003 | Extender integridad, objetos y metadatos a modelos, métricas y mapas |
| RNF-BDD-004 | Respaldo y restauración probados de base y Storage |
| RNF-REN-001 | Medir consultas < 1,5 s con una carga definida |
| RNF-REN-002 | Proceso completo < 15 min incluyendo el modelo |
| RNF-RES-001 | Añadir LightGBM y SHAP |
| RNF-CAL-001 | Verificar el 100 % de los requisitos funcionales |
| RNF-CAL-004 | Disponibilidad ≥ 99,5 %: Render gratuito no la garantiza |
| RNF-CAL-006 | Mantener ≥ 80 %; el frontend no mide cobertura |
| RNF-CAL-008, RNF-RES-002 | Misma imagen en desarrollo, pruebas y producción; verificado solo en Render |
| RNF-OTR-001 | Traducir mensajes técnicos que salen en inglés |
| RNF-OTR-002 | Reejecutar todo el flujo, modelo incluido, con datos nuevos |
| RNF-OTR-003 | Registro de incidentes y cambios operativos |
| RNF-USA-001 | Prueba con analistas: ≥ 90 % de tareas completadas |
| RIE-HW-001 | Comprobar en equipos y móviles reales |

Implementados hoy dentro de su alcance actual: RF-001 a RF-005, RF-013, RIE-UI-003 y 004, RNF-BDD-001 a 003, RNF-CAL-005 y 006, RNF-OTR-004 y 005. RIE-CM-001 (HTTPS) está verificado. De RF-001 falta probar Sentinel-1 y precipitación reales. La validación con técnicos de gestión de riesgos tampoco se ha hecho.

### 8.5 Gestiones que dependen del equipo

- Pedir al GAD el límite urbano oficial y a la SGR registros posteriores a julio de 2023 (borradores en [fuentes-de-datos.md](fuentes-de-datos.md)).
- Confirmar las condiciones del DEM y del INEC.
- Decidir la precipitación y, en su caso, Sentinel-1.
- Validar con hidrología: radio de densidad, resolución hidrológica, remuestreo.
- Comparar las variables con QGIS o SAGA.
- Fijar carga de referencia, periodo de disponibilidad, política de respaldo y protocolo de usabilidad.
- Respaldar `datos/`.

## 9. Trampas conocidas

- La CSP de `frontend/vercel.json` autoriza direcciones exactas: actualizarla si cambia Supabase o la API.
- Las capas densas superan los tiempos máximos de consulta: usar las funciones GeoJSON paginadas.
- `xmin` está reservado en PostgreSQL; las cuadrículas usan `min_x`…`max_y`.
- Tailwind elimina clases construidas dinámicamente.
- PowerShell 5.1 interpola `${…}` entre comillas dobles: editar plantillas de JavaScript con la herramienta de edición.
- `python -I` ignora `PYTHONIOENCODING`: usar `-X utf8`.
- Earth Search: `sentinel-2-c1-l2a` incluye el desfase +1000; `sentinel-2-l2a` ya lo resta aunque sus metadatos lo declaren.
- El CLI de Supabase bloquea escrituras sin autorización en ejecuciones de agente: preguntar.

## 10. Documentación por actualizar

- [README.md](../README.md): la fila del flujo verificado y «Falta confirmarlo en Render» quedaron atrás.
- [hoja-de-ruta.md](hoja-de-ruta.md): la fase 2 aún duda de que Render alcance y parte de «Antes de empezar» ya está hecho.
