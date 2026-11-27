import json

import rasterio
from conftest import SAMPLES, job_context, polygon, write_geojson

from app.worker import run_job


def completed(gateway):
    return gateway.called("complete_ingest")[-1]["r"]


def reference_from(gateway):
    """Convierte el perímetro recién importado en la cuadrícula de referencia."""
    result = completed(gateway)
    return result["grid"] | {
        "is_test_material": result["is_test_material"],
        "perimeter": gateway.features[0]["geometry"],
    }


def import_perimeter(gateway, settings, test=True):
    job, _ = job_context(gateway, SAMPLES / "PRUEBA_sintetica_perimetro.geojson", "perimeter", test=test)
    assert run_job(job, gateway, settings) == "succeeded"
    gateway.reference = reference_from(gateway)
    return completed(gateway)


def test_perimeter_import_registers_geometry_grid_and_linked_files(gateway, settings):
    result = import_perimeter(gateway, settings)
    assert result["feature_count"] == 1 and len(gateway.features) == 1
    assert result["is_test_material"] and result["coverage_pct"] == 100
    assert result["grid"]["resolution_m"] == 12.5 and result["grid"]["epsg"] == 32617
    assert {a["kind"] for a in result["assets"]} == {"processed_vector", "grid_mask"}
    assert result["original"]["kind"] == "original" and len(result["original"]["sha256"]) == 64
    for asset in result["assets"]:
        assert (gateway.root / asset["object_path"]).stat().st_size == asset["size_bytes"]
        assert asset["processing"]["source_sha256"] == result["original"]["sha256"]
    with rasterio.open(gateway.root / result["assets"][1]["object_path"]) as mask:
        assert int((mask.read(1) == 1).sum()) == result["grid"]["cells_inside"]


def test_invalid_layer_is_rejected_and_nothing_is_stored(gateway, settings):
    job, _ = job_context(gateway, SAMPLES / "PRUEBA_invalida_autointerseccion.geojson", "perimeter")
    assert run_job(job, gateway, settings) == "invalid"
    failure = gateway.called("fail_job")[0]
    assert failure["p_outcome"] == "invalid" and failure["p_code"] == "invalid_geometry"
    assert failure["p_original"]["sha256"]
    assert not gateway.features and not gateway.called("complete_ingest")
    assert not (gateway.root / "processed").exists()


def test_raster_is_normalized_onto_the_reference_grid(gateway, settings):
    import_perimeter(gateway, settings)
    job, _ = job_context(gateway, SAMPLES / "PRUEBA_sintetica_elevacion.tif", "elevation", value_type="continuous")
    assert run_job(job, gateway, settings) == "succeeded"
    result = completed(gateway)
    assert result["normalization_status"] == "done" and result["grid_id"] == gateway.reference["id"]
    assert result["raster_metadata"]["nodata"] == [-32768.0]
    assert 80 < result["coverage_pct"] < 100
    with rasterio.open(gateway.root / result["assets"][0]["object_path"]) as output:
        assert output.nodata == -9999.0
        assert (output.width, output.height) == (gateway.reference["width"], gateway.reference["height"])
        assert output.tags()["GEOFLOOD_RESAMPLING"] == "bilinear"


def test_raster_without_perimeter_waits_for_a_grid_and_can_be_normalized_later(gateway, settings):
    job, version = job_context(
        gateway, SAMPLES / "PRUEBA_sintetica_precipitacion.tif", "precipitation", value_type="continuous"
    )
    assert run_job(job, gateway, settings) == "succeeded"
    first = completed(gateway)
    assert first["normalization_status"] == "pending_grid" and first["assets"] == []
    original_path = first["original"]["object_path"]

    import_perimeter(gateway, settings)
    job, _ = job_context(gateway, SAMPLES / "PRUEBA_sintetica_precipitacion.tif", "precipitation", kind="normalize")
    gateway.context["original"] = {"sha256": first["original"]["sha256"]}
    assert run_job(job, gateway, settings) == "succeeded"
    done = gateway.called("complete_normalize")[0]["r"]
    assert done["assets"][0]["kind"] == "normalized_raster" and done["coverage_pct"] > 50
    assert (gateway.root / original_path).exists()


def test_normalization_detects_a_changed_original(gateway, settings):
    job, _ = job_context(gateway, SAMPLES / "PRUEBA_sintetica_precipitacion.tif", "precipitation", kind="normalize")
    gateway.context["original"] = {"sha256": "0" * 64}
    assert run_job(job, gateway, settings) == "invalid"
    assert gateway.called("fail_job")[0]["p_code"] == "integrity"


def test_vector_layer_reports_features_outside_the_perimeter(gateway, settings, tmp_path):
    import_perimeter(gateway, settings)
    gateway.features.clear()
    outside = {"type": "Point", "coordinates": [-79.50, 0.90]}
    inside = {"type": "Point", "coordinates": [-79.65, 0.96]}
    source = write_geojson(tmp_path / "inv.geojson", [inside, outside])
    job, _ = job_context(gateway, source, "flood_inventory")
    assert run_job(job, gateway, settings) == "succeeded"
    result = completed(gateway)
    assert "outside_perimeter" in {w["code"] for w in result["warnings"]}
    assert result["processing_info"]["reference_perimeter"]["features_intersecting"] == 1
    json.dumps(result)


def test_internal_failure_removes_partial_files(gateway, settings, tmp_path):
    from app.errors import ApiError

    gateway.rpc_errors["complete_ingest"] = ApiError(502, "supabase_error", "caído")
    job, _ = job_context(gateway, write_geojson(tmp_path / "p.geojson", [polygon()]), "perimeter")
    assert run_job(job, gateway, settings) == "failed"
    assert gateway.called("fail_job")[0]["p_outcome"] == "failed"
    assert not list((gateway.root / "processed").rglob("*.*"))


def test_job_that_is_not_pending_is_ignored(gateway, settings):
    assert run_job("00000000-0000-0000-0000-000000000000", gateway, settings) == "skipped"


def test_file_over_the_limit_is_rejected_with_a_clear_reason(gateway, settings, tmp_path):
    job, _ = job_context(gateway, write_geojson(tmp_path / "p.geojson", [polygon()]), "perimeter")
    assert run_job(job, gateway, settings.model_copy(update={"max_upload_bytes": 10})) == "invalid"
    assert gateway.called("fail_job")[0]["p_code"] == "file_too_large"
