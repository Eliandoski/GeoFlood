"""HAND: altura sobre el drenaje en terrenos de forma conocida."""

import numpy as np
from conftest import write_tif

from app.geo.grid import GridSpec
from app.geo.hand import DRAINAGE_AREA_M2, compute_hand, height_above_drainage, steepest_descent
from app.geo.terrain import fill_depressions, flow_accumulation


def valley(rows=60, columns=41, side=2.0, along=0.1):
    """Valle en V que baja hacia las filas altas, con el cauce en la columna central."""
    r, c = np.mgrid[0:rows, 0:columns]
    return 100 + side * np.abs(c - columns // 2) + along * (rows - r)


def analyse(dem, cell=30.0, area=DRAINAGE_AREA_M2):
    filled = fill_depressions(dem)
    accumulated, _ = flow_accumulation(filled, cell)
    return height_above_drainage(dem, filled, accumulated, cell, area)


def test_height_is_measured_above_the_channel_each_cell_drains_to():
    dem = valley()
    # Umbral alto: solo el fondo del valle acumula lo suficiente para ser cauce.
    hand, drainage = analyse(dem, area=300 * 900)
    centre = dem.shape[1] // 2
    assert drainage[30, centre] and not drainage[30, centre + 1] and hand[drainage].max() == 0
    assert (hand >= 0).all()
    # Lejos de las salidas, la altura sobre el cauce es la de la ladera más lo que baja el cauce.
    for offset in (3, 8, 15):
        value = hand[30, centre + offset]
        assert 2.0 * offset - 0.5 <= value <= 2.0 * offset + 0.1 * offset + 0.5
        assert value == hand[30, centre - offset]
    assert np.all(np.diff(hand[30, centre:]) > 0)


def test_a_smaller_drainage_threshold_never_raises_the_height():
    dem = valley() + np.random.default_rng(1).normal(0, 0.3, (60, 41))
    coarse, few = analyse(dem, area=200 * 900)
    fine, many = analyse(dem, area=10 * 900)
    assert many.sum() > few.sum() and (many | ~few).all()
    assert fine.mean() < coarse.mean()


def test_a_plane_without_channels_measures_above_its_outlet():
    r, c = np.mgrid[0:20, 0:20]
    dem = 50.0 + (19 - r)  # todo baja en línea recta hacia la última fila
    hand, drainage = analyse(dem, area=1e12)
    assert drainage[19].all() and not drainage[:19, 1:19].any()
    assert np.allclose(hand[:, 10], dem[:, 10] - dem[19, 10])


def test_depressions_and_gaps_do_not_give_negative_heights():
    dem = valley(30, 31)
    dem[10:13, 5:8] -= 40  # hondonada: se rellena para encontrar la salida
    dem[20:23, 22:25] = np.nan
    hand, drainage = analyse(dem, area=15 * 900)
    assert np.isnan(hand[21, 23]) and not drainage[21, 23]
    assert np.isfinite(hand[np.isfinite(dem)]).all() and np.nanmin(hand) == 0


def test_descent_follows_the_steepest_neighbour():
    filled = np.array([[9.0, 8.0, 7.0], [8.0, 6.0, 1.0], [7.0, 5.0, 4.0]])
    down = steepest_descent(filled, 1.0).reshape(3, 3)
    assert down[1, 1] == 5 and down[1, 2] == 5  # el más bajo se queda en sí mismo
    assert down[0, 0] == 4  # en diagonal baja 3 en 1,41 frente a 1 en línea recta


def test_the_variable_is_delivered_on_the_common_grid(tmp_path):
    spec = GridSpec(32617, 12.5, 650_000, 106_000, 651_000, 107_000, 80, 80)
    dem = valley(200, 201).astype("float32")
    path = write_tif(tmp_path / "dem.tif", dem, 647_500, 109_500, 30, crs="EPSG:32617")
    mask = np.ones(spec.shape, dtype=bool)
    mask[:5] = False
    code, name, unit, values, parameters = compute_hand(path, spec, mask)
    assert (code, unit) == ("hand", "m") and "HAND" in name
    assert values.shape == spec.shape and (values[:5] == -9999).all()
    assert values[mask].min() >= 0 and values[mask].max() > 10
    assert parameters["drainage_area_m2"] == 500_000 and parameters["drainage_cells"] > 0
