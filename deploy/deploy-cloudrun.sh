#!/usr/bin/env bash
# Despliega la API (Cloud Run) y el trabajo de procesamiento (Cloud Run Jobs).
# Pensado para Google Cloud Shell: no requiere instalar nada en tu computadora.
#
#   export PROJECT_ID=mi-proyecto
#   export SUPABASE_URL=https://xxxxxxxx.supabase.co
#   export ALLOWED_ORIGINS=https://mi-visor.vercel.app
#   bash deploy/deploy-cloudrun.sh
#
# La primera vez pide la clave secreta de Supabase y la guarda en Secret Manager.
# Para cambiarla: UPDATE_SECRET=1 bash deploy/deploy-cloudrun.sh
set -euo pipefail

: "${PROJECT_ID:?Define PROJECT_ID}"
: "${SUPABASE_URL:?Define SUPABASE_URL}"
: "${ALLOWED_ORIGINS:?Define ALLOWED_ORIGINS (URL del visor en Vercel, separadas por comas)}"
# Montreal, junto a la región ca-central-1 del proyecto Supabase de GeoFlood.
REGION="${REGION:-northamerica-northeast1}"

SERVICE=geoflood-api
JOB=geoflood-worker
REPOSITORY=geoflood
SECRET=geoflood-supabase-secret-key
API_SA="geoflood-api@${PROJECT_ID}.iam.gserviceaccount.com"
WORKER_SA="geoflood-worker@${PROJECT_ID}.iam.gserviceaccount.com"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TAG="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPOSITORY}/backend:${TAG}"

gcloud config set project "$PROJECT_ID" >/dev/null

echo "1/7 Activando servicios…"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iam.googleapis.com

echo "2/7 Repositorio de imágenes y cuentas de servicio…"
gcloud artifacts repositories describe "$REPOSITORY" --location "$REGION" >/dev/null 2>&1 \
  || gcloud artifacts repositories create "$REPOSITORY" --location "$REGION" --repository-format docker
for name in geoflood-api geoflood-worker; do
  gcloud iam service-accounts describe "${name}@${PROJECT_ID}.iam.gserviceaccount.com" >/dev/null 2>&1 \
    || gcloud iam service-accounts create "$name" --display-name "$name"
done

echo "3/7 Clave secreta en Secret Manager…"
if ! gcloud secrets describe "$SECRET" >/dev/null 2>&1; then
  gcloud secrets create "$SECRET" --replication-policy automatic
  UPDATE_SECRET=1
fi
if [ "${UPDATE_SECRET:-0}" = "1" ]; then
  read -r -s -p "Pega la clave secreta de Supabase (sb_secret_…): " key
  echo
  [ -n "$key" ] || { echo "No se recibió ninguna clave." >&2; exit 1; }
  printf '%s' "$key" | gcloud secrets versions add "$SECRET" --data-file=-
  unset key
fi
for account in "$API_SA" "$WORKER_SA"; do
  gcloud secrets add-iam-policy-binding "$SECRET" --member "serviceAccount:${account}" \
    --role roles/secretmanager.secretAccessor >/dev/null
done

echo "4/7 Construyendo la imagen con Cloud Build…"
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format 'value(projectNumber)')"
# En proyectos nuevos Cloud Build usa la cuenta de Compute Engine, que necesita este rol.
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member "serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role roles/cloudbuild.builds.builder --condition None >/dev/null
gcloud builds submit "$ROOT/backend" --tag "$IMAGE"

# El separador «@@» permite comas dentro de ALLOWED_ORIGINS.
COMMON="^@@^SUPABASE_URL=${SUPABASE_URL}@@STORAGE_BUCKET=geodata"

echo "5/7 Desplegando el trabajo de procesamiento…"
gcloud run jobs deploy "$JOB" --image "$IMAGE" --region "$REGION" --service-account "$WORKER_SA" \
  --command python --args=-m,app.worker \
  --cpu 2 --memory 4Gi --task-timeout 900 --max-retries 0 \
  --set-env-vars "${COMMON}@@ALLOWED_ORIGINS=${ALLOWED_ORIGINS}" \
  --set-secrets "SUPABASE_SECRET_KEY=${SECRET}:latest"

echo "6/7 Permiso para que la API lance el trabajo…"
gcloud run jobs add-iam-policy-binding "$JOB" --region "$REGION" \
  --member "serviceAccount:${API_SA}" --role roles/run.jobsExecutorWithOverrides >/dev/null

echo "7/7 Desplegando la API…"
# Es pública en la red (la usa el navegador); cada operación exige sesión y permiso.
gcloud run deploy "$SERVICE" --image "$IMAGE" --region "$REGION" --service-account "$API_SA" \
  --allow-unauthenticated --cpu 1 --memory 1Gi --min-instances 0 --max-instances 3 \
  --set-env-vars "${COMMON}@@ALLOWED_ORIGINS=${ALLOWED_ORIGINS}@@JOB_RUNNER=cloudrun@@GCP_PROJECT_ID=${PROJECT_ID}@@GCP_REGION=${REGION}@@CLOUD_RUN_JOB_NAME=${JOB}@@JOB_STALE_MINUTES=30" \
  --set-secrets "SUPABASE_SECRET_KEY=${SECRET}:latest"

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)')"
echo
echo "API desplegada: $URL"
curl --fail --silent --show-error "$URL/health" && echo
echo "Define en Vercel  VITE_API_URL=$URL  y  VITE_MAX_UPLOAD_MB=50,  y vuelve a desplegar el visor."
