# Trazabilidad de requisitos

Fecha de verificación: 28 de noviembre de 2026. Base: ERS ISO/IEC/IEEE 29148:2018 de GeoFlood-AI.

**Estado:** *Implementado* = código y verificación ejecutada. *Parcial* = cubre una parte. *Sin verificar* = configurado, falta probarlo en la nube.

En producción (Vercel, Render y Supabase) funcionan los módulos 1 y 2, incluidos el DEM y Sentinel-2 reales. Los **módulos 3 y 4** se ejecutaron en producción con datos reales.

Verificación: **U** pruebas unitarias · **S** prueba SQL en el proyecto Supabase (transacción revertida) · **E** extremo a extremo en navegador, con API y worker locales contra Supabase real.

## Implementados

| Requisito | Dónde | Verificación | Estado |
|---|---|---|---|
| RF-001 Ingesta ráster | `backend/app/geo/raster.py` | U, E; DEM ALOS y Sentinel-2 reales importados en producción | Implementado; falta probar Sentinel-1 y precipitación reales |
| RF-002 Ingesta vectorial | `backend/app/geo/vector.py` | U (las 4 categorías), E (perímetro, cauces, red vial) | Implementado; falta el perímetro oficial |
| RF-003 Normalización a 12,5 m | `geo/grid.py`, `geo/raster.py` | U, E, `check_outputs.py` sobre archivos de Storage | Implementado |
| RF-004 Versionado y metadatos | migración `…0002` | U, S, E | Implementado |
| RF-005 Variables derivadas | `geo/terrain.py`, `geo/spectral.py`, `geo/variables.py` | U, S, E, contrastes con datos reales | Implementado: TWI, SPI, NDVI, NDBI, distancias y densidades, además de elevación y pendiente. Falta comparar con QGIS o SAGA |
| RF-006 Multicolinealidad | `geo/modeling.py`, tabla `model_variables` | U, ejecución local con datos reales | Implementado; ejecutado en producción |
| RF-007 Entrenamiento espacial | `geo/modeling.py`, `training.py` | U (incluida la ausencia de fuga), ejecución local | Implementado; ejecutado en producción |
| RF-008 Inferencia | `geo/modeling.py`, tabla `maps` | U, ejecución local | Implementado; ejecutado en producción |
| RF-009 Clasificación Jenks | `geo/classify.py`, tabla `maps` | U (contra búsqueda exhaustiva), ejecución local | Implementado; ejecutado en producción |
| RF-010 Explicabilidad | `geo/explain.py`, tabla `model_shap` | U (contra el cálculo directo), ejecución local | Implementado; ejecutado en producción |
| RIE-UI-002 Gráficos SHAP | `components/Explanation.jsx` | Navegador con respuestas simuladas y en la web publicada | Implementado; verificado en producción |
| RNF-CAL-003 Cinco particiones sin fuga | `geo/modeling.py` | U, ejecución local | Implementado; ejecutado en producción |
| RF-013 Autorización por roles | migraciones, `app/auth.py` | U, S, E (positivos y negativos) | Implementado |
| RIE-UI-003 Errores sin resultados incompletos | cierre transaccional `complete_ingest` | U, E | Implementado |
| RIE-UI-004 Adaptación móvil | `frontend/` | E a 390 px, sin desplazamiento horizontal | Implementado |
| RNF-BDD-001 Integridad | claves foráneas y restricciones | S | Implementado |
| RNF-BDD-002 PostGIS, GiST y objetos | migración `…0002` | S, E | Implementado |
| RNF-BDD-003 Metadatos | `layer_versions`, `layer_assets` | E | Implementado |
| RNF-CAL-005 JWT y RBAC | `app/auth.py`, RLS | U, S, E | Implementado |
| RNF-CAL-006 Cobertura ≥ 80 % | `backend/tests` | 93 % del backend | Implementado en backend; el frontend no tiene medición |
| RNF-OTR-004 Licencias | `license_terms`, obligatorias al importar datos reales y al publicar | U, S | Implementado |
| RNF-OTR-005 Datos personales | vista pública sin cuentas ni atributos | S, E | Implementado |

## Parciales o sin verificar

| Requisito | Situación |
|---|---|
| RF-011 Publicación en visor | Capas vectoriales publicables; sin mapas de susceptibilidad ni filtros por clase. La publicación se probó en SQL y el dibujo en el visor con respuestas simuladas; falta publicar una capa real (el material sintético no se publica) |
| RF-012 Exportación | Descarga de originales y derivados; sin reportes ni GeoTIFF/GeoJSON de resultados |
| RF-014 Auditoría | Bitácora de importaciones, trabajos, publicaciones y roles; sin pantalla de consulta |
| RF-015 Autenticación | Inicio y cierre de sesión con Supabase Auth (JWT firmados ES256); no es un proveedor OIDC externo |
| RF-016 Gestión de cuentas | Alta en Supabase y roles por SQL; sin pantalla de administración |
| RIE-UI-001 Visor SIG | Mapa navegable y filtro por capa; leyenda de cinco clases pendiente |
| RIE-SW-001 Identidad | Igual que RF-015 |
| RIE-SW-002 Formatos y WMS/WFS | Importa GeoTIFF, GeoJSON y GeoPackage; **WMS/WFS pendientes** |
| RIE-CM-001 HTTPS | Verificado en Vercel (redirección, CSP y HSTS), en la API de Render (redirección) y en Supabase |
| RNF-USA-002 Interpretación | Aviso en el visor sobre susceptibilidad y alertas; se completará con los mapas |
| RNF-REN-001 Consulta < 1,5 s | Una página de geometrías tarda decenas de milisegundos en la base con 20 000 líneas; falta medir de extremo a extremo con la carga acordada |
| RNF-CAL-002 Meta del modelo | **No se cumple:** AUC-ROC 0,652 y Brier 0,256 (meta ≥ 0,92 y ≤ 0,10). El sistema marca el modelo como no aceptado |
| RNF-CAL-007 Reproducibilidad | Semilla, entradas, hiperparámetros, conjunto y modelos guardados; repetición idéntica en local y mismas métricas en Render. Sin DVC ni MLflow |
| RNF-REN-002 Proceso < 15 min | En Render, las diez variables sobre 195 824 celdas tardaron 127 s (27 de noviembre de 2026). Entrenamiento, inferencia, clases y SHAP tardaron 111 s en Render |
| RNF-RES-001 Stack | Python 3.12, GDAL/Rasterio, GeoPandas, FastAPI, React y Leaflet; LightGBM añadido; SHAP con el TreeSHAP de LightGBM, sin la librería `shap` |
| RNF-RES-002 Contenedores | `Dockerfile` con versiones fijadas; imagen construida y en ejecución en Render |
| RNF-CAL-008 Portabilidad | Una sola imagen para Render y Cloud Run; verificada en Render, no en Cloud Run |
| RNF-OTR-001 Idioma | Interfaz en español (algunos mensajes técnicos de GEOS aparecen en inglés) |
| RNF-OTR-002 Actualización | Nuevas versiones y renormalización disponibles |

## Pendientes

RNF-BDD-004 (respaldo y restauración), RNF-RES-003 (WMS/WFS), RNF-CAL-001 y 004, RNF-OTR-003 (incidentes), RNF-USA-001 (prueba con analistas) y RIE-HW-001 (equipos reales). Ver [hoja de ruta](hoja-de-ruta.md).

## Decisiones que la ERS dejaba abiertas

Validar con las partes interesadas:

| Tema | Decisión adoptada |
|---|---|
| Delimitación | Perímetro urbano completo (sin piloto parcial) |
| CRS de la cuadrícula | EPSG:32617 |
| Remuestreo | Tabla en [datos geoespaciales](datos-geoespaciales.md) |
| Quién publica | `admin` y `data_admin`; el analista importa y procesa |
| Autenticación | Supabase Auth |
| Límite de archivo | 25 MB en Render gratuito (el bucket admite 50 MB) |
| Alojamiento del backend | **Render en lugar de Google Cloud Run** (sin cuenta de facturación): trabajos en cola dentro del mismo contenedor. Afecta a RNF-REN y a la disponibilidad (RNF-CAL-004), que el plan gratuito no garantiza |
