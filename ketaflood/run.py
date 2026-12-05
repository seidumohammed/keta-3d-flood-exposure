"""Run the whole pipeline: python -m ketaflood.run"""

import json

import numpy as np
import pandas as pd
from scipy import ndimage
from shapely.geometry import mapping

from . import buildings, exposure, fetch
from . import config as cfg


def _num(value, digits=1):
    return None if not np.isfinite(value) else round(float(value), digits)


def main() -> None:
    print("Reading OpenStreetMap footprints...")
    osm = fetch.osm_buildings()
    gdf = buildings.parse_footprints(osm, cfg.BBOX)
    if gdf.empty:
        raise RuntimeError("No footprints returned for the study area")
    utm = gdf.to_crs(cfg.UTM_EPSG)
    n = len(gdf)
    print(f"  {n} footprints")

    print("Reading Open Buildings 2.5D heights...")
    height, presence, transform = fetch.building_rasters()
    labels = buildings.footprint_labels(utm.geometry, height.shape, transform)
    sensitivity = {}
    for threshold in cfg.PRESENCE_SENSITIVITY:
        h, _ = buildings.footprint_heights(labels, height, presence, n, threshold, cfg.OB_NODATA)
        sensitivity[str(threshold)] = {
            "footprints_with_height": int(np.isfinite(h).sum()),
            "median_height_m": _num(np.nanmedian(h), 2),
        }
        if threshold == cfg.PRESENCE_THRESHOLD:
            heights = h

    # Agreement between the two sources. This is not an accuracy figure for either.
    detected = presence >= cfg.PRESENCE_THRESHOLD
    reach = int(round(4 / cfg.OB_READ_RES_M))
    near_osm = ndimage.binary_dilation(labels > 0, iterations=reach)
    _, any_pixel = buildings.footprint_heights(
        labels, height, presence, n, cfg.PRESENCE_THRESHOLD, cfg.OB_NODATA
    )
    agreement = {
        "detected_building_pixels_within_4m_of_osm": _num(near_osm[detected].mean(), 3),
        "osm_footprints_with_detected_pixel": _num((any_pixel > 0).mean(), 3),
    }
    levels = {}
    for tag, h in zip(gdf.levels, heights):
        if pd.notna(tag) and np.isfinite(h):
            levels.setdefault(str(tag), []).append(float(h))
    level_check = {
        k: {"n": len(v), "median_height_m": round(float(np.median(v)), 1)}
        for k, v in sorted(levels.items())
    }

    print("Reading Copernicus GLO-30 terrain...")
    dem, wbm, hem, dem_transform = fetch.terrain()
    water = wbm > 0
    ground = exposure.ground_grid(dem, water)
    points = utm.geometry.representative_point().to_crs(4326)
    x, y = points.x.to_numpy(), points.y.to_numpy()
    z = exposure.sample(ground, dem_transform, x, y)
    z_cell = exposure.sample(dem, dem_transform, x, y)
    area = utm.geometry.area.to_numpy()
    volume = area * heights

    # first_wet: the lowest tested level at which each building is below water and
    # linked to it. Raising the terrain by an offset equals lowering the water by the same
    # amount, so this one number covers every (level, offset) pair, here and in the web map.
    offsets = [int(o) for o in cfg.DEM_OFFSETS_M]
    low, high = cfg.MAP_LEVEL_RANGE_M
    steps = np.arange(low, high + cfg.MAP_LEVEL_STEP_M, cfg.MAP_LEVEL_STEP_M)
    first_wet = exposure.first_connected_level(ground, water, dem_transform, x, y, z, steps)
    scenarios = []
    for level in cfg.WATER_LEVELS_M:
        connected = {o: first_wet <= level - o for o in offsets}
        row = exposure.summarise(z, volume, connected, level)
        row["below_using_raw_dem_cell"] = int((z_cell < level).sum())
        scenarios.append(row)

    land_z = ground[~water & np.isfinite(ground)]
    hem_land = hem[~water & (hem != cfg.HEM_NODATA)]
    summary = {
        "study_area_bbox": cfg.BBOX,
        "osm_snapshot": cfg.OSM_DATE,
        "footprints": n,
        "footprint_area_m2": round(float(area.sum())),
        "presence_threshold": cfg.PRESENCE_THRESHOLD,
        "footprints_with_height": int(np.isfinite(heights).sum()),
        "height_percentiles_m": {
            str(p): _num(np.nanpercentile(heights, p), 1) for p in (10, 50, 90, 99)
        },
        "height_threshold_sensitivity": sensitivity,
        "source_agreement": agreement,
        "osm_levels_tag_check": level_check,
        "ground_elevation_land_percentiles_m": {
            str(p): _num(np.percentile(land_z, p), 2) for p in (5, 25, 50, 75, 95)
        },
        "building_ground_percentiles_m": {
            str(p): _num(np.nanpercentile(z, p), 2) for p in (5, 25, 50, 75, 95)
        },
        "footprints_without_elevation": int((~np.isfinite(z)).sum()),
        "dem_error_estimate_land_median_m": _num(np.median(hem_land), 2),
        "dem_sigma_assumed_m": round(cfg.DEM_SIGMA_M, 2),
        "scenarios": scenarios,
    }

    features = []
    simple = utm.geometry.simplify(0.5).to_crs(4326)
    for i, geom in enumerate(simple):
        shape = mapping(geom)
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[round(px, 6), round(py, 6)] for px, py in ring]
                        for ring in shape["coordinates"]
                    ],
                },
                "properties": {
                    "id": gdf.osm_id.iloc[i],
                    "a": round(float(area[i])),
                    "h": _num(heights[i]),
                    "z": _num(z[i], 2),
                    "k": _num(first_wet[i], 2),
                },
            }
        )

    # Land cells of the terrain grid, for the low-ground layer in the web map.
    wet_grid = exposure.first_wet_grid(ground, water, steps)
    rows, cols = np.nonzero(np.isfinite(wet_grid))
    t = dem_transform
    terrain = {
        "origin": [t.c, t.f],
        "cell": [t.a, t.e],
        "cells": [[int(c), int(r), round(float(wet_grid[r, c]), 2)] for r, c in zip(rows, cols)],
    }

    for folder in (cfg.PROCESSED, cfg.WEB_DATA):
        folder.mkdir(parents=True, exist_ok=True)
    (cfg.PROCESSED / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (cfg.WEB_DATA / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (cfg.WEB_DATA / "buildings.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")),
        encoding="utf-8",
    )
    (cfg.WEB_DATA / "terrain.json").write_text(
        json.dumps(terrain, separators=(",", ":")), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
