# GeoFlood-AI

Plataforma para identificar zonas susceptibles a inundaciones en la ciudad de Esmeraldas, Ecuador. Esta primera entrega implementa el **módulo 1: gestión de datos geoespaciales**.

Todavía **no genera mapas de susceptibilidad**. No hace monitoreo en tiempo real ni emite alertas oficiales.

## Estado

| Parte | Estado |
|---|---|
| Base de datos, RLS y Storage en Supabase (`hulhpvgkhwbatlmzwlof`) | Aplicado (3 migraciones) |
| Flujo navegador → API → worker → PostGIS → mapa | Verificado con API, worker y visor **locales** contra el Supabase real |
| API y trabajo en Google Cloud Run | Configurado, **sin desplegar** |
| Visor en Vercel | Configurado, **sin desplegar** |
| Imagen de Docker | Definida, **sin construir** (la construye el flujo de GitHub Actions o Cloud Build) |
| Perímetro urbano oficial | **Pendiente**: solo se ha probado con geometrías sintéticas |

Detalle por requisito: [docs/trazabilidad.md](docs/trazabilidad.md).

## Arquitectura

```
Navegador (Vercel: React + Vite + Tailwind + Leaflet)
 │  1. Inicia sesión ─────────────────────────────► Supabase Auth
 │  2. Registra la importación ───────────────────► API FastAPI (Cloud Run)
 │  3. Sube el archivo (TUS, ruta autorizada) ────► Supabase Storage privado
 │  4. Pide procesar con la referencia ───────────► API ──► Cloud Run Job
 │                                                          │ descarga, valida, normaliza
 │                                                          ▼
 └─ 5. Lee estado, metadatos y geometrías ◄────── PostgreSQL + PostGIS (RLS)
```

- El navegador **solo lee** de la base. Toda escritura pasa por funciones SQL que ejecuta el backend y que vuelven a comprobar el permiso de la persona.
- La clave secreta de Supabase existe únicamente en Secret Manager (Cloud Run).
- El visor público usa dos funciones que devuelven solo capas publicadas, sin atributos de origen ni datos de cuentas.

## Estructura

| Carpeta | Contenido |
|---|---|
| `frontend/` | Visor público y panel técnico (carpeta raíz en Vercel) |
| `backend/` | API, worker, procesamiento geoespacial, `Dockerfile` y pruebas |
| `supabase/` | Migraciones y pruebas SQL |
| `deploy/` | Script de despliegue para Cloud Shell |
| `samples/` | Archivos **sintéticos** para probar desde el navegador |
| `scripts/verify/` | Verificación de extremo a extremo |
| `docs/` | Datos geoespaciales, trazabilidad y hoja de ruta |

Variables de entorno: [.env.example](.env.example).

## Puesta en producción

Orden recomendado: GitHub → cuentas en Supabase → Vercel → Cloud Run → conectar Vercel con la API. No necesitas instalar Python, Docker ni PostgreSQL.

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

El proyecto **GeoFlood** ya tiene las migraciones aplicadas. Falta, en el panel de Supabase:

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

### 4. API y trabajo en Cloud Run

Necesitas un proyecto de Google Cloud con facturación activa. Abre [Cloud Shell](https://shell.cloud.google.com) y ejecuta:

```bash
git clone https://github.com/TU_USUARIO/geoflood-ai.git && cd geoflood-ai
export PROJECT_ID=tu-proyecto-gcp
export SUPABASE_URL=https://hulhpvgkhwbatlmzwlof.supabase.co
export ALLOWED_ORIGINS=https://tu-visor.vercel.app
bash deploy/deploy-cloudrun.sh
```

El script pide la clave secreta (Supabase → Settings → API Keys → *Secret keys*), la guarda en Secret Manager, construye la imagen con Cloud Build y despliega:

| Recurso | Configuración |
|---|---|
| Servicio `geoflood-api` | 1 CPU, 1 GiB, de 0 a 3 instancias, acceso público con sesión obligatoria en cada operación |
| Job `geoflood-worker` | 2 CPU, 4 GiB, 15 minutos, sin reintentos automáticos |
| Permiso de la API sobre el job | `roles/run.jobsExecutorWithOverrides` |

La región por defecto es `northamerica-northeast1` (Montreal), junto a la de Supabase; cámbiala con `export REGION=…`. Si tu organización prohíbe servicios públicos, la opción `--allow-unauthenticated` fallará y habrá que pedir la excepción.

Para actualizar: `git pull` y vuelve a ejecutar el script. Si la primera ejecución falla porque una cuenta de servicio recién creada «no existe», espera un minuto y repítela.

### 5. Conectar el visor con la API

En Vercel define `VITE_API_URL` con la URL que imprimió el script (sin barra final) y haz **Redeploy**.

- Las vistas previas de Vercel tienen otra dirección: para que puedan usar la API, añádela a `ALLOWED_ORIGINS`.
- Si usas un dominio propio para la API, añádelo a `connect-src` en `frontend/vercel.json` (hoy admite `*.supabase.co` y `*.run.app`).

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

Resultado de esta entrega (27 de noviembre de 2026): 78 pruebas del backend (87 % de cobertura), 5 del frontend, reglas SQL de acceso y rendimiento, 21 de 21 verificaciones desde el navegador (Microsoft Edge) y el visor público con una capa simulada.

## Límites conocidos

- Archivos de hasta **50 MB**. Para escenas satelitales grandes, recórtalas al área de estudio, o sube el límite a la vez en Supabase (límite global y bucket `geodata`), en `MAX_UPLOAD_BYTES` y en `frontend/src/lib/labels.js`.
- Hasta 50 000 entidades por capa vectorial.
- En el visor público solo se publican capas **vectoriales**; los rásteres se descargan desde el panel.
- Las cuentas y los roles se gestionan desde Supabase; aún no hay pantalla de administración.
- No hay respaldo automatizado ni restauración probada de capas y metadatos.
- Un trabajo interrumpido puede reintentarse desde el panel pasados 30 minutos y puede dejar archivos derivados sin registro en `processed/`.

## Documentación

- [Datos geoespaciales: validaciones, cuadrícula, remuestreo y modelo](docs/datos-geoespaciales.md)
- [Trazabilidad de requisitos](docs/trazabilidad.md)
- [Hoja de ruta: variables, LightGBM, Jenks y SHAP](docs/hoja-de-ruta.md)

La interfaz reutiliza el sistema visual y los componentes generales de *Alertas Esmeraldas*.
