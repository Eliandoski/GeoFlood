# syntax=docker/dockerfile:1
# Imagen única para el servicio (API) y el trabajo (worker) de Cloud Run.
# Base fijada por digest; GDAL, PROJ y GEOS quedan fijados por los wheels de requirements.txt.
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Bibliotecas del sistema: libexpat1 la usan los wheels de GDAL; libgomp1, LightGBM.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libexpat1 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --require-hashes --only-binary=:all: -r requirements.txt

COPY app ./app
# El build falla si cambian las versiones nativas esperadas o si LightGBM no carga.
RUN python -m app.versions --check && python -c "import lightgbm"

RUN useradd --system --uid 10001 --no-create-home geoflood
USER geoflood

# Servicio (API). El trabajo usa la misma imagen con: python -m app.worker
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
