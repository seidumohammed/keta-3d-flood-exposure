"""Offline tests on small synthetic inputs."""

import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import box

from ketaflood import buildings, exposure, fetch


def _ring(x0, y0, x1, y1):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return [{"lon": x, "lat": y} for x, y in pts]


def test_parse_footprints_keeps_closed_rings_inside_bbox():
    payload = {
        "elements": [
            {"type": "way", "id": 1, "geometry": _ring(0.1, 0.1, 0.2, 0.2), "tags": {}},
            {"type": "way", "id": 2, "geometry": _ring(5, 5, 6, 6), "tags": {}},
            {"type": "way", "id": 3, "geometry": _ring(0.3, 0.3, 0.4, 0.4)[:3], "tags": {}},
            {
                "type": "relation",
                "id": 4,
                "members": [{"role": "outer", "geometry": _ring(0.5, 0.5, 0.6, 0.6)}],
                "tags": {"building:levels": "2"},
            },
        ]
    }
    gdf = buildings.parse_footprints(payload, (0, 0, 1, 1))
    assert list(gdf.osm_id) == ["w1", "r4"]
    assert gdf.levels.isna().tolist() == [True, False]
    assert gdf.levels.iloc[1] == "2"


def test_footprint_heights_use_median_of_detected_pixels_only():
    transform = from_origin(0, 4, 1, 1)
    labels = buildings.footprint_labels(
        [box(0, 2, 2, 4), box(2, 0, 4, 2), box(0, 0, 1, 1)], (4, 4), transform
    )
    height = np.zeros((4, 4), dtype="float32")
    presence = np.zeros((4, 4), dtype="float32")
    height[0:2, 0:2] = [[2, 4], [6, 100]]
    presence[0:2, 0:2] = [[0.9, 0.9], [0.9, 0.1]]  # the 100 m pixel is not a building
    height[2:4, 2:4] = [[3, 5], [-99, 7]]
    presence[2:4, 2:4] = 0.9
    h, counts = buildings.footprint_heights(labels, height, presence, 3, 0.34)
    assert h[0] == 4 and h[1] == 5
    assert np.isnan(h[2])
    assert list(counts) == [3, 3, 0]


def test_ground_grid_takes_local_land_minimum_and_ignores_water():
    dem = np.array([[0.0, 5.0, 9.0, 9.0, 9.0], [0.0, 4.0, 8.0, 9.0, 9.0], [0.0, 6.0, 7.0, 9.0, 9.0]])
    water = np.zeros(dem.shape, dtype=bool)
    water[:, 0] = True
    ground = exposure.ground_grid(dem, water, window=3)
    assert ground[1, 1] == 4  # the 0 m water neighbours are not used
    assert ground[1, 4] == 9
    assert np.isnan(exposure.ground_grid(dem, np.ones(dem.shape, bool))).all()


def test_connected_to_water_excludes_enclosed_hollows():
    ground = np.full((5, 7), 9.0)
    water = np.zeros((5, 7), dtype=bool)
    water[:, 0] = True
    ground[2, 1:3] = 0.5  # touches water
    ground[2, 5] = 0.5  # hollow behind higher ground
    wet = exposure.connected_to_water(ground, water, 1.0)
    assert wet[2, 1] and wet[2, 2]
    assert not wet[2, 5]
    assert not wet[:, 0].any()


def test_sample_returns_nan_outside_grid():
    grid = np.arange(4.0).reshape(2, 2)
    transform = from_origin(0, 2, 1, 1)
    out = exposure.sample(grid, transform, [0.5, 1.5, 3.0], [1.5, 0.5, 0.5])
    assert out[0] == 0 and out[1] == 3 and np.isnan(out[2])


def test_probability_below_is_half_at_the_level_and_90_percent_interval_holds():
    sigma = 4 / 1.645
    p = exposure.probability_below([2.0, -2.0, 6.0], 2.0, sigma)
    assert p[0] == pytest.approx(0.5)
    assert p[1] == pytest.approx(0.95, abs=0.001)
    assert p[2] == pytest.approx(0.05, abs=0.001)


def test_summarise_ranges_are_ordered_and_skip_unknown_elevation():
    z = np.array([-3.0, 0.5, 1.5, 5.0, 7.0, np.nan])
    volume = np.array([10.0, 20.0, np.nan, 40.0, 50.0, 60.0])
    connected = {k: z + k < 2.0 for k in (-2.0, 0.0, 2.0)}
    s = exposure.summarise(z, volume, connected, 2.0)
    assert s["buildings_with_elevation"] == 5
    assert s["below"] == 3
    assert s["connected_by_dem_offset"] == {"-2": 3, "+0": 3, "+2": 1}
    assert s["below_even_if_dem_reads_4m_low"] == 1
    assert s["possibly_below_if_dem_reads_4m_high"] == 4
    assert s["built_volume_connected_m3"] == 30


def test_snap_to_grid_expands_to_whole_pixels_of_the_source_grid():
    # A grid offset by half a pixel, like GLO-30.
    transform = from_origin(-0.5, 10.5, 1, 1)
    w, s, e, n = fetch.snap_to_grid((1.0, 2.0, 3.0, 4.0), transform)
    assert (w, s, e, n) == (0.5, 1.5, 3.5, 4.5)


def test_first_connected_level_matches_each_flood_extent():
    ground = np.full((3, 5), 9.0)
    water = np.zeros((3, 5), dtype=bool)
    water[:, 0] = True
    ground[1, 1:4] = [0.5, 2.5, 0.5]  # a hollow behind a 2.5 m ridge
    transform = from_origin(0, 3, 1, 1)
    x, y = np.array([1.5, 3.5, 4.5]), np.array([1.5, 1.5, 1.5])
    z = exposure.sample(ground, transform, x, y)
    out = exposure.first_connected_level(ground, water, transform, x, y, z, [1, 2, 3])
    assert out[0] == 1  # beside the water
    assert out[1] == 3  # only once the ridge is overtopped
    assert np.isinf(out[2])


def test_first_wet_grid_gives_lowest_level_per_land_cell():
    ground = np.full((3, 5), 9.0)
    water = np.zeros((3, 5), dtype=bool)
    water[:, 0] = True
    ground[1, 1:4] = [0.5, 2.5, 0.5]
    out = exposure.first_wet_grid(ground, water, [3.0, 1.0, 2.0])
    assert out[1, 1] == 1 and out[1, 2] == 3 and out[1, 3] == 3
    assert np.isinf(out[1, 4]) and np.isinf(out[1, 0])
