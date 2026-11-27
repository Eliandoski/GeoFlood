import json
import shutil
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.errors import ApiError

SAMPLES = Path(__file__).resolve().parents[2] / "samples"

SQUARE = [[-79.66, 0.95], [-79.64, 0.95], [-79.64, 0.97], [-79.66, 0.97], [-79.66, 0.95]]


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        supabase_url="https://proyecto.supabase.co",
        supabase_secret_key="sb_secret_prueba",
        allowed_origins="https://visor.example",
        job_runner="local",
    )


def write_geojson(path: Path, geometries: list, crs: str | None = None, properties: dict | None = None) -> Path:
    document = {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": properties or {}, "geometry": g} for g in geometries],
    }
    if crs:
        document["crs"] = {"type": "name", "properties": {"name": crs}}
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def write_tif(path: Path, data: np.ndarray, west: float, north: float, step: float, crs="EPSG:4326", **options) -> Path:
    bands = data if data.ndim == 3 else data[None]
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=bands.shape[2],
        height=bands.shape[1],
        count=bands.shape[0],
        dtype=bands.dtype.name,
        crs=crs,
        transform=from_origin(west, north, step, step),
        **options,
    ) as dataset:
        dataset.write(bands)
    return path


def polygon(ring=SQUARE) -> dict:
    return {"type": "Polygon", "coordinates": [ring]}


class FakeGateway:
    """Doble de Supabase: Storage en un directorio y funciones SQL simuladas lo justo."""

    def __init__(self, root: Path):
        self.root = root
        self.calls: list = []
        self.features: list = []
        self.access: dict = {}
        self.versions: dict = {}
        self.context: dict | None = None
        self.reference: dict | None = None
        self.rpc_errors: dict = {}

    def rpc(self, name, params=None):
        params = params or {}
        self.calls.append((name, params))
        if name in self.rpc_errors:
            raise self.rpc_errors[name]
        if name == "get_user_access":
            return self.access.get(params["p_user"])
        if name == "claim_job":
            context, self.context = self.context, None
            return context
        if name == "add_features":
            self.features.extend(json.loads(json.dumps(params["p_features"])))
            return len(params["p_features"])
        if name == "reference_grid":
            return self.reference
        if name == "create_upload":
            version = str(uuid.uuid4())
            return {
                "version_id": version,
                "version_number": 1,
                "object_path": f"uploads/{params['p_actor']}/{version}/{params['p']['filename']}",
            }
        if name == "request_job":
            return str(uuid.uuid4())
        json.dumps(params)  # todo lo que viaja a SQL debe ser serializable
        return None

    def called(self, name):
        return [p for n, p in self.calls if n == name]

    def select(self, table, params):
        record = self.versions.get(params["id"].removeprefix("eq."))
        return [record] if record else []

    def _path(self, path):
        return self.root / path

    def object_info(self, bucket, path):
        target = self._path(path)
        return {"size": target.stat().st_size} if target.exists() else None

    def put(self, path, source: Path):
        target = self._path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    def download(self, bucket, path, destination, max_bytes):
        source = self._path(path)
        if source.stat().st_size > max_bytes:
            raise ApiError(413, "file_too_large", "grande")
        shutil.copyfile(source, destination)

    def upload(self, bucket, path, source, content_type):
        if self._path(path).exists():
            raise AssertionError(f"no se debe sobrescribir {path}")
        self.put(path, source)

    def remove(self, bucket, paths):
        for path in paths:
            self._path(path).unlink(missing_ok=True)


@pytest.fixture
def gateway(tmp_path) -> FakeGateway:
    return FakeGateway(tmp_path / "storage")


def job_context(gateway: FakeGateway, source: Path, category: str, kind="ingest", test=False, value_type=None):
    version_id, job_id = str(uuid.uuid4()), str(uuid.uuid4())
    path = f"uploads/u/{version_id}/{source.name}"
    gateway.put(path, source)
    data_type = "raster" if category in ("elevation", "satellite", "precipitation") else "vector"
    gateway.context = {
        "job": {"id": job_id, "kind": kind},
        "version": {
            "id": version_id,
            "upload_path": path,
            "data_type": data_type,
            "is_test_material": test,
            "value_type": value_type,
            "validation_warnings": [],
        },
        "layer": {"category": category},
        "original": None,
    }
    return job_id, version_id
