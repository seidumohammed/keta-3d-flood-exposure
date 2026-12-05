"""Footprints from OpenStreetMap and a height for each one from the 2.5D rasters."""

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from shapely import make_valid
from shapely.geometry import Polygon


def parse_footprints(payload: dict, bbox: tuple[float, float, float, float]) -> gpd.GeoDataFrame:
    """Closed building ways and outer rings of building relations whose centre is in bbox."""
    rows = []
    for el in payload.get("elements", []):
        if el["type"] == "way":
            rings = [el.get("geometry", [])]
        else:
            rings = [
                m.get("geometry", []) for m in el.get("members", []) if m.get("role") == "outer"
            ]
        for ring in rings:
            coords = [(p["lon"], p["lat"]) for p in ring]
            if len(coords) < 4 or coords[0] != coords[-1]:
                continue
            geom = make_valid(Polygon(coords))
            parts = [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon"]
            if not parts:
                continue
            geom = max(parts, key=lambda g: g.area)
            c = geom.representative_point()
            if not (bbox[0] <= c.x <= bbox[2] and bbox[1] <= c.y <= bbox[3]):
                continue
            tags = el.get("tags", {})
            rows.append(
                {
                    "osm_id": f"{el['type'][0]}{el['id']}",
                    "levels": tags.get("building:levels"),
                    "geometry": geom,
                }
            )
    return gpd.GeoDataFrame(rows, columns=["osm_id", "levels", "geometry"], crs=4326)


def footprint_labels(geoms, shape, transform) -> np.ndarray:
    """Raster where each pixel holds 1 + the index of the footprint covering its centre."""
    return rasterize(
        ((g, i + 1) for i, g in enumerate(geoms)),
        out_shape=shape,
        transform=transform,
        fill=0,
        dtype="int32",
    )


def footprint_heights(labels, height, presence, n, threshold, nodata=-99.0):
    """Median height per footprint over pixels the model marks as building.

    Returns (heights, pixel_counts). Footprints with no qualifying pixel get NaN.
    """
    use = (labels > 0) & (presence >= threshold) & (height != nodata)
    ids = labels[use] - 1
    values = height[use]
    order = np.lexsort((values, ids))
    ids, values = ids[order], values[order]
    counts = np.bincount(ids, minlength=n)
    starts = np.concatenate(([0], np.cumsum(counts)[:-1]))
    out = np.full(n, np.nan)
    has = counts > 0
    lo = starts[has] + (counts[has] - 1) // 2
    hi = starts[has] + counts[has] // 2
    out[has] = (values[lo] + values[hi]) / 2
    return out, counts
