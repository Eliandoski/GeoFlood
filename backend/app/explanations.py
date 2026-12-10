"""Consulta de la explicación de una celda: lee los resultados guardados por el entrenamiento.

Las bibliotecas geoespaciales se cargan solo al consultar, para que el servicio arranque ligero.
"""

import json
import math
import os
import tempfile
import threading
from pathlib import Path

from .errors import ApiError

MAX_BYTES = 64 * 1024 * 1024
KEPT_FILES = 3  # modelos cuya explicación se conserva en disco
NO_RESULT = "En ese punto no hay resultado: está fuera del perímetro o sobre agua."


class ModelFiles:
    """Archivos de resultados de un modelo, descargados una vez y verificados."""

    def __init__(self, gateway, directory: Path | None = None):
        self.gateway = gateway
        self.directory = directory or Path(tempfile.gettempdir()) / "geoflood-explicaciones"
        self._lock = threading.Lock()
        self._verified: set[str] = set()

    def fetch(self, name: str, asset: dict, suffix: str = ".tif") -> Path:
        """Descarga el archivo una vez, comprueba su SHA-256 y lo reutiliza."""
        from .geo.common import sha256_file

        destination = self.directory / f"{name}{suffix}"
        with self._lock:
            if asset["sha256"] in self._verified and destination.exists():
                return destination
            self.directory.mkdir(parents=True, exist_ok=True)
            partial = destination.with_suffix(".parcial")
            self.gateway.download(asset["bucket"], asset["object_path"], partial, MAX_BYTES)
            if sha256_file(partial) != asset["sha256"]:
                partial.unlink(missing_ok=True)
                raise ApiError(502, "integrity", "El archivo no coincide con el registrado (SHA-256).")
            os.replace(partial, destination)
            self._verified.add(asset["sha256"])
            stored = sorted(self.directory.glob(f"*{suffix}"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in [p for p in stored if p != destination][KEPT_FILES - 1 :]:
                old.unlink(missing_ok=True)
        return destination

    def classes_geojson(self, model_id: str) -> dict:
        """Mapa de clases del modelo como GeoJSON, con los datos necesarios para citarlo."""
        from .geo.export import classes_geojson

        models = self.gateway.select(
            "models", {"id": f"eq.{model_id}", "status": "eq.succeeded", "select": "number,finished_at,summary"}
        )
        maps = self.gateway.select(
            "maps", {"model_id": f"eq.{model_id}", "kind": "eq.classes", "select": "bucket,object_path,sha256,breaks"}
        )
        if not models or not maps:
            raise ApiError(404, "not_found", "Este modelo no tiene mapa de clases.")
        model = models[0]
        accepted = bool(model["summary"].get("target", {}).get("met"))
        metadata = {
            "sistema": "GeoFlood-AI",
            "modelo_numero": model["number"],
            "modelo_id": model_id,
            "generado": model["finished_at"],
            "modelo_aceptado": accepted,
            "auc_roc": model["summary"].get("auc", {}).get("mean"),
            "brier": model["summary"].get("brier", {}).get("mean"),
            "aviso": "Susceptibilidad relativa a inundaciones; no indica cuándo ocurrirá un evento ni es una alerta."
            + ("" if accepted else " MODELO NO ACEPTADO: resultado preliminar, no usar para decidir."),
        }
        prepared = self.prepared_polygons(model_id)
        if prepared is not None:
            prepared["metadata"] = metadata | prepared.get("metadata", {})
            return prepared
        # Modelos entrenados antes de guardar los polígonos: se vectoriza el ráster al consultar.
        return classes_geojson(self.fetch(f"{model_id}-clases", maps[0]), maps[0]["breaks"], metadata)

    def prepared_polygons(self, model_id: str) -> dict | None:
        """Polígonos guardados por el entrenamiento, verificados con su SHA-256; None si el modelo no los tiene."""
        assets = self.gateway.select(
            "model_assets",
            {"model_id": f"eq.{model_id}", "kind": "eq.class_polygons", "select": "kind,bucket,object_path,sha256"},
        )
        # Solo se acepta un archivo declarado como polígonos; cualquier otra fila se ignora.
        assets = [a for a in assets if a.get("kind") == "class_polygons"]
        if not assets:
            return None
        path = self.fetch(f"{model_id}-poligonos", assets[0], ".geojson")
        return json.loads(path.read_text(encoding="utf-8"))

    def explain(self, model_id: str, longitude: float, latitude: float) -> dict:
        import rasterio
        from rasterio.warp import transform
        from rasterio.windows import Window

        from .geo.classify import CLASSES

        assets = self.gateway.select(
            "model_assets",
            {"model_id": f"eq.{model_id}", "kind": "eq.contributions", "select": "bucket,object_path,sha256"},
        )
        if not assets:
            raise ApiError(
                404, "not_found", "Este modelo no tiene explicación guardada. Entrena uno nuevo para obtenerla."
            )
        described = {
            row["code"]: row
            for row in self.gateway.select(
                "model_variables", {"model_id": f"eq.{model_id}", "select": "code,name,unit"}
            )
        }
        with rasterio.open(self.fetch(model_id, assets[0]), driver="GTiff") as dataset:
            xs, ys = transform("EPSG:4326", dataset.crs, [longitude], [latitude])
            column, row = ~dataset.transform * (xs[0], ys[0])
            if not (0 <= column < dataset.width and 0 <= row < dataset.height):
                raise ApiError(404, "outside_area", NO_RESULT)
            values = dataset.read(window=Window(math.floor(column), math.floor(row), 1, 1))[:, 0, 0]
            if values[0] == dataset.nodata:
                raise ApiError(404, "outside_area", NO_RESULT)
            bands = dict(zip(dataset.descriptions, (float(v) for v in values), strict=True))
            base = float(dataset.tags()["GEOFLOOD_BASE_VALUE"])
        contributions = [
            {
                "code": code,
                "name": described.get(code, {}).get("name", code),
                "unit": described.get(code, {}).get("unit", ""),
                "value": round(bands[f"value:{code}"], 4),
                "contribution": round(bands[name], 5),
            }
            for name in bands
            if name.startswith("shap:")
            for code in [name.removeprefix("shap:")]
        ]
        number = int(bands["class"])
        return {
            "longitude": longitude,
            "latitude": latitude,
            "probability": round(bands["probability"], 5),
            "class": number,
            "class_name": CLASSES[number - 1],
            "base": round(base, 5),
            "score": round(base + sum(bands[f"shap:{c['code']}"] for c in contributions), 5),
            "units": "log-odds",
            "contributions": sorted(contributions, key=lambda item: -abs(item["contribution"])),
        }
