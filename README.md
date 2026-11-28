# GeoFlood-AI

Plataforma para identificar zonas susceptibles a inundaciones en la ciudad de Esmeraldas, Ecuador. Implementa el **módulo 1: gestión de datos geoespaciales** y el **módulo 2: variables geoespaciales** (elevación, pendiente, TWI, SPI, NDVI, NDBI, distancias y densidades). El **módulo 3: análisis predictivo** (VIF, LightGBM con cinco particiones espaciales e inferencia) está en producción.

Todavía **no publica mapas de susceptibilidad**: el primer modelo con datos reales no alcanza la meta de la ERS. No hace monitoreo en tiempo real ni emite alertas oficiales.

## Estado

| Parte | Estado |
|---|---|
| Base de datos, RLS y Storage en Supabase (`hulhpvgkhwbatlmzwlof`) | Aplicado (7 migraciones); registro público desactivado |
| Visor en Vercel | Publicado: <https://geoflood-esmeraldas.vercel.app> |
| API y procesamiento en Render (plan gratuito) | Publicado: <https://geoflood-api-cup5.onrender.com> (`/health`, versiones nativas, sesión obligatoria y CORS verificados) |
| Google Cloud Run | Alternativa configurada, **no se usa**: exige cuenta de facturación |
| Flujo navegador → API → worker → PostGIS → mapa | **Verificado en producción** (Vercel, Render y Supabase) con el perímetro sintético: 11 s de espera y 4,4 s de proceso con el servicio ya activo. La batería completa de 21 verificaciones se ejecutó en local, antes de la cola de trabajos |
| Imagen de Docker | Construida en Render con las versiones de GDAL, PROJ y GEOS fijadas |
| Datos reales | Área censal del INEC, cauces y vías de OpenStreetMap e inundaciones de la SGR ([fuentes](docs/fuentes-de-datos.md)) |
| Módulo 3 | En producción; entrenado en Render en 72 s con las mismas métricas que en local. Resultado: AUC-ROC 0,652 y Brier 0,256 ([detalle](docs/datos-geoespaciales.md)) |
| Módulo 4 | En producción: modelo nuevo entrenado en Render en 111 s, con los mismos cortes e importancias que en local; consulta por punto probada |
| Límite urbano municipal oficial | **Pendiente** |

Detalle por requisito: [docs/trazabilidad.md](docs/trazabilidad.md).

## Arquitectura

```
Navegador (Vercel: React + Vite + Tailwind + Leaflet)
 │  1. Inicia sesión ─────────────────────────────► Supabase Auth
 │  2. Registra la importación ───────────────────► API FastAPI (Render)
 │  3. Sube el archivo (TUS, ruta autorizada) ────► Supabase Storage privado
 │  4. Pide procesar con la referencia ───────────► API ──► cola ──► worker
 │                                                      (mismo contenedor, de uno en uno)
 │                                                          │ descarga, valida, normaliza
 │                                                          ▼
 └─ 5. Lee estado, metadatos y geometrías ◄────── PostgreSQL + PostGIS (RLS)
```

- El navegador **solo lee** de la base. Toda escritura pasa por funciones SQL que ejecuta el backend y que vuelven a comprobar el permiso de la persona.
- La clave secreta de Supabase existe únicamente en el entorno del backend (Render).
- El visor público usa dos funciones que devuelven solo capas publicadas, sin atributos de origen ni datos de cuentas.

**Cambio respecto al diseño inicial:** se preveía Google Cloud Run (servicio y Jobs). Como exige una cuenta de facturación, la API y el procesamiento se alojan en Render con el mismo `Dockerfile`. El modo se elige con `JOB_RUNNER` (`local` o `cloudrun`).

## Estructura

| Carpeta o archivo | Contenido |
|---|---|
| `frontend/` | Visor público y panel técnico (carpeta raíz en Vercel) |
| `backend/` | API, worker, procesamiento geoespacial, `Dockerfile` y pruebas |
| `render.yaml` | Configuración del servicio en Render |
| `supabase/` | Migraciones y pruebas SQL |
| `deploy/` | Despliegue alternativo en Cloud Run |
| `samples/` | Archivos **sintéticos** para probar desde el navegador |
| `scripts/verify/` | Verificación de extremo a extremo |
| `docs/` | Datos geoespaciales, trazabilidad y hoja de ruta |

Variables de entorno: [.env.example](.env.example).

## Puesta en producción

Orden recomendado: GitHub → cuentas en Supabase → Vercel → Render → conectar Vercel con la API. No necesitas instalar Python, Docker ni PostgreSQL.

### 1. Subir a GitHub

Crea un repositorio vacío (recomendado: privado) en github.com y, desde esta carpeta:

```bash
git add .
git commit -m "GeoFlood-AI: gestión de datos geoespaciales"
git remote add origin https://github.com/TU_USUARIO/geoflood-ai.git
git push -u origin main
```

La pestaña **Actions** ejecutará las pruebas, construirá la imagen y arrancará el contenedor. Revisa que termine en verde antes de desplegar.

### 2. Supabase

El proyecto **GeoFlood** ya tiene las migraciones aplicadas (en otro proyecto, ejecuta también `supabase/tests/reglas_variables.sql`). Falta, en el panel de Supabase:

1. **Desactivar el registro público:** Authentication → Sign In / Providers → desactiva *Allow new users to sign up*. Una cuenta sin rol no puede ver nada, pero conviene que solo la administración cree cuentas.
2. **Crear tu cuenta:** Authentication → Users → *Add user* (marca *Auto Confirm User*).
3. **Asignar un rol:** SQL Editor:

   ```sql
   select public.grant_role('correo@ejemplo.com', 'admin');
   ```

| Rol | Ver capas | Importar | Procesar | Publicar | Bitácora | Cuentas |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| `admin` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `data_admin` | ✓ | ✓ | ✓ | ✓ | ✓ | |
| `analyst` | ✓ | ✓ | ✓ | | | |
| `risk_manager`, `planner` | ✓ | | | | | |

Para retirar un rol: `select public.revoke_role('correo@ejemplo.com', 'analyst');`. Para desactivar una cuenta por completo: `update public.profiles set is_active = false where user_id = '<uuid>';`.

<details>
<summary>Aplicar las migraciones en otro proyecto Supabase</summary>

Usa un proyecto independiente, no el de otra aplicación. Desde Cloud Shell o cualquier equipo con Node:

```bash
npx supabase@3.4.0 login
npx supabase@3.4.0 link --project-ref TU_PROJECT_ID
npx supabase@3.4.0 db push --linked
npx supabase@3.4.0 db query --linked -f supabase/tests/reglas_acceso.sql        # se revierte solo
npx supabase@3.4.0 db query --linked -f supabase/tests/rendimiento_geojson.sql  # se revierte solo
```

</details>

### 3. Visor en Vercel

1. En vercel.com: **Add New → Project** e importa el repositorio de GitHub.
2. **Root Directory:** `frontend`. Framework: *Vite* (el resto lo toma de `frontend/vercel.json`).
3. Variables de entorno:

   | Variable | Valor |
   |---|---|
   | `VITE_SUPABASE_URL` | `https://hulhpvgkhwbatlmzwlof.supabase.co` |
   | `VITE_SUPABASE_PUBLISHABLE_KEY` | Supabase → Settings → API Keys → *Publishable key* |
   | `VITE_API_URL` | Déjala vacía por ahora |

4. **Deploy** y copia la URL de producción (`https://…vercel.app`).

Cada `git push` a `main` vuelve a desplegar. **Nunca** pongas la clave secreta en Vercel.

### 4. API y procesamiento en Render

Plan gratuito. La documentación consultada no exige tarjeta; si el registro la pide, no continúes.

1. Entra en <https://dashboard.render.com> con tu cuenta de GitHub y autoriza el acceso al repositorio.
2. **New → Blueprint**, elige el repositorio. Render leerá `render.yaml`.
3. Cuando pida `SUPABASE_SECRET_KEY`, pega la clave secreta (Supabase → Settings → API Keys → *Secret keys*). Solo ahí.
4. Aplica el Blueprint y espera a que el servicio quede **Live**.
5. Abre `https://TU-SERVICIO.onrender.com/health`: debe responder `{"status":"ok",…}`. `/health/native` muestra las versiones de GDAL y PROJ.

<details>
<summary>Crear el servicio a mano (si el Blueprint pide datos de pago o falla)</summary>

**New → Web Service**, elige el repositorio y configura:

| Campo | Valor |
|---|---|
| Language / Runtime | Docker |
| Region | Ohio |
| Root Directory | `backend` |
| Instance Type | **Free** |
| Health Check Path | `/health` |

En **Environment Variables** copia las claves y valores de `render.yaml`, y añade `SUPABASE_SECRET_KEY`.

</details>

Cada `git push` a `main` vuelve a desplegar cuando GitHub Actions termina en verde.

**Cómo se comporta el plan gratuito** (512 MB de RAM, 0,1 CPU):

- Tras 15 minutos sin visitas el servicio se duerme; la primera solicitud tarda alrededor de un minuto. El panel lo despierta al abrir el formulario y lo mantiene activo mientras esperas un trabajo.
- Los trabajos se procesan de uno en uno. Si el servicio se reinicia, los pendientes vuelven a la cola; uno interrumpido a medias puede reintentarse pasados 15 minutos.
- Render puede reiniciarlo en cualquier momento y desaconseja este plan para producción.

### 5. Conectar el visor con la API

En Vercel, **Settings → Environment Variables**, define `VITE_API_URL` con la URL de Render (sin barra final) y haz **Redeploy**.

- Las vistas previas de Vercel tienen otra dirección: para que puedan usar la API, añádela a `ALLOWED_ORIGINS` en Render.
- `connect-src` en `frontend/vercel.json` autoriza solo este proyecto de Supabase y `https://geoflood-api-cup5.onrender.com`. Si cambia cualquiera de las dos direcciones, actualízalo ahí.

<details>
<summary>Alternativa: Google Cloud Run (requiere cuenta de facturación)</summary>

En [Cloud Shell](https://shell.cloud.google.com):

```bash
git clone https://github.com/TU_USUARIO/geoflood-ai.git && cd geoflood-ai
export PROJECT_ID=tu-proyecto-gcp
export SUPABASE_URL=https://hulhpvgkhwbatlmzwlof.supabase.co
export ALLOWED_ORIGINS=https://geoflood-esmeraldas.vercel.app
bash deploy/deploy-cloudrun.sh
```

El script guarda la clave secreta en Secret Manager, construye la imagen y despliega el servicio `geoflood-api` (1 CPU, 1 GiB) y el job `geoflood-worker` (2 CPU, 4 GiB, 15 minutos, sin reintentos), con `roles/run.jobsExecutorWithOverrides` para la API. Región por defecto: `northamerica-northeast1`. Define en Vercel `VITE_API_URL` y `VITE_MAX_UPLOAD_MB=50`, y añade esa dirección a `connect-src` en `frontend/vercel.json`. Si falla porque una cuenta de servicio recién creada «no existe», repítelo pasado un minuto.

</details>

### 6. Comprobación final

1. Entra en `https://tu-visor.vercel.app/acceso` con tu cuenta.
2. **Importar capa** → *Perímetro urbano* → `samples/PRUEBA_sintetica_perimetro.geojson`, marcando **Es material de prueba**.
3. Debe pasar a **Válida**, mostrar sus metadatos y dibujarse en el mapa.
4. Carga `samples/PRUEBA_invalida_autointerseccion.geojson`: debe quedar **Rechazada** con la causa.
5. Abre el visor sin sesión: el material de prueba no debe aparecer.

## Importar el perímetro oficial

1. Consigue el archivo oficial del **perímetro urbano completo** de Esmeraldas y confirma sus condiciones de uso.
2. Formato: GeoJSON, GeoPackage (una sola capa) o Shapefile en ZIP con `.shx`, `.dbf` y `.prj`. Máximo 50 MB.
3. Debe ser poligonal, válido y declarar su sistema de referencia. Varias partes se unen en un solo perímetro y se avisa.
4. Importa **sin** marcar *material de prueba*, indicando fuente, fecha y condiciones de uso.
5. Compara el mapa y la superficie calculada con la fuente oficial.
6. Con el rol `data_admin` o `admin`, pulsa **Publicar en el visor**.
7. Vuelve a **normalizar** los rásteres cargados antes: la cuadrícula de referencia pasa a ser la oficial.

El sistema comprueba forma, validez, CRS, ubicación y superficie, pero **no puede saber si un archivo es el oficial**: esa verificación es del equipo.

## Variables geoespaciales

En el panel, **Variables** → elige las entradas (elevación, imagen Sentinel-2, cauces, vías), la resolución del terreno y el radio de densidad → **Calcular variables**. Se usa la cuadrícula de referencia. Cada cálculo muestra sus mapas, estadísticas, avisos, entradas y archivos GeoTIFF. Los requiere el permiso `layers.process`; cualquier rol técnico puede consultarlos.

## Modelo de susceptibilidad

1. Importa la capa SCL de Sentinel-2 como **Máscara de agua** (agua = clase 6; también admite una máscara binaria con agua = 1).
2. En **Modelo**, elige el cálculo de variables, el inventario, la máscara y los cauces. Los parámetros iniciales se fijaron antes de entrenar; no los cambies solo para mejorar las métricas.
3. **Entrenar modelo** (permiso `layers.process`). Se muestran AUC-ROC y Brier por partición, VIF, mapa de probabilidad relativa y archivos reproducibles.
4. El entrenamiento genera también las **cinco clases Jenks** y la **explicación SHAP**: importancia de cada variable, efecto según su valor y, tocando el mapa, la explicación de un punto.
5. Si no cumple AUC-ROC ≥ 0,92 y Brier ≤ 0,10 queda como **no aceptado**. Los mapas del modelo todavía no se pueden publicar en el visor.

## Verificación

```bash
# Backend (lo mismo que ejecuta GitHub Actions)
cd backend && pip install -r requirements-dev.txt && pytest --cov=app && ruff check .

# Frontend
cd frontend && npm ci && npm test && npm run build
```

Extremo a extremo: crea cuentas temporales en el proyecto indicado, usa solo material sintético y lo borra al terminar (la bitácora conserva las operaciones). Requiere la clave secreta; ejecútalo solo en un entorno de confianza.

```bash
# Terminal 1, en backend/:  SUPABASE_URL, SUPABASE_SECRET_KEY, JOB_RUNNER=local,
#                           ALLOWED_ORIGINS=http://localhost:4173
uvicorn app.main:app --port 8000
# Terminal 2: compila frontend/ con VITE_API_URL=http://127.0.0.1:8000 y luego, en scripts/verify/:
npm ci && API_URL=http://127.0.0.1:8000 npm run serve
# Terminal 3, en scripts/verify/:  BASE_URL=http://localhost:4173  API_URL=http://127.0.0.1:8000
#                                  SUPABASE_URL  SUPABASE_PUBLISHABLE_KEY  SUPABASE_SECRET_KEY
npm run e2e && python check_outputs.py salida
# Visor público con una capa publicada simulada (no necesita claves ni escribe nada):
node visor.mjs
```

Resultados: 149 pruebas del backend (93 % de cobertura) y 6 del frontend (28 de noviembre de 2026); reglas SQL de acceso, rendimiento, variables, modelos y mapas; 22 de 22 verificaciones desde el navegador (27 de noviembre, módulos 1 y 2; aún no cubren el 3 ni el 4), con API y worker locales contra el Supabase real. En producción (Render), las diez variables se calcularon con datos reales en 127 s, con las mismas medianas que en local.

## Límites conocidos

- En Render gratuito: archivos de hasta **25 MB**, **15 000 entidades** por capa vectorial, rásteres de hasta **10 millones de valores** (ancho × alto × bandas) y cuadrículas de hasta 4 millones de celdas. Recorta las escenas satelitales al área de estudio.
- Estos límites se midieron en Windows: el caso más pesado usó unos 330 MB en el proceso de trabajo, más unos 60 MB de la API. Falta confirmarlo en Render.
- En Cloud Run pueden subirse hasta 50 MB y 50 000 entidades (variables `MAX_*` y `VITE_MAX_UPLOAD_MB`).
- En el visor público solo se publican capas **vectoriales**; los rásteres se descargan desde el panel.
- Las cuentas y los roles se gestionan desde Supabase; aún no hay pantalla de administración.
- No hay respaldo automatizado ni restauración probada de capas y metadatos.
- Un trabajo interrumpido puede reintentarse desde el panel y puede dejar archivos derivados sin registro en `processed/`.

## Documentación

- [Datos geoespaciales: validaciones, cuadrícula, remuestreo, variables y modelo](docs/datos-geoespaciales.md)
- [Fuentes de datos: qué se descargó, de dónde y con qué condiciones](docs/fuentes-de-datos.md)
- [Trazabilidad de requisitos](docs/trazabilidad.md)
- [Hoja de ruta: variables, LightGBM, Jenks y SHAP](docs/hoja-de-ruta.md)

La interfaz reutiliza el sistema visual y los componentes generales de *Alertas Esmeraldas*.
