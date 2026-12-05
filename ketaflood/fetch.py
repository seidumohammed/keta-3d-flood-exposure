"""Download the three open datasets for the study area and cache them in data/raw."""

import json
import time

import numpy as np
import rasterio
import requests
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds

from . import config as cfg


def osm_buildings() -> dict:
    """Building ways and relations from Overpass, as they stood on cfg.OSM_DATE."""
    path = cfg.RAW / "osm_buildings.json"
    if not path.exists():
        w, s, e, n = cfg.BBOX
        query = (
            f'[out:json][timeout:180][date:"{cfg.OSM_DATE}"];'
            f'(way["building"]({s},{w},{n},{e});relation["building"]({s},{w},{n},{e}););'
            "out tags geom;"
        )
        for attempt in range(4):
            r = requests.post(
                cfg.OVERPASS_URL,
                data={"data": query},
                headers={"User-Agent": cfg.USER_AGENT},
                timeout=300,
            )
            if r.status_code not in (429, 502, 503, 504):  # public server busy
                break
            time.sleep(30 * (attempt + 1))
        r.raise_for_status()
        payload = r.json()
        if "remark" in payload:  # Overpass reports timeouts inside a 200 response
            raise RuntimeError(f"Overpass: {payload['remark']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def snapped_utm_bounds(res: float) -> tuple[float, float, float, float]:
    """Study area in UTM, expanded outwards to whole multiples of res."""
    w, s, e, n = transform_bounds(4326, cfg.UTM_EPSG, *cfg.BBOX)
    return (
        np.floor(w / res) * res,
        np.floor(s / res) * res,
        np.ceil(e / res) * res,
        np.ceil(n / res) * res,
    )


def building_rasters():
    """Height and presence mosaics at cfg.OB_READ_RES_M. Returns (height, presence, transform)."""
    path = cfg.RAW / "open_buildings_2023.npz"
    res = cfg.OB_READ_RES_M
    left, bottom, right, top = snapped_utm_bounds(res)
    transform = from_origin(left, top, res, res)
    if not path.exists():
        shape = (int((top - bottom) / res), int((right - left) / res))
        height = np.full(shape, cfg.OB_NODATA, dtype="float32")
        presence = np.full(shape, cfg.OB_NODATA, dtype="float32")
        for tile in cfg.OB_TILES:
            with rasterio.open(f"{cfg.OB_BASE}{tile}") as ds:
                l = max(left, ds.bounds.left)
                r = min(right, ds.bounds.right)
                b = max(bottom, ds.bounds.bottom)
                t = min(top, ds.bounds.top)
                if l >= r or b >= t:
                    continue
                window = from_bounds(l, b, r, t, ds.transform).round_offsets().round_lengths()
                out = (2, int(round((t - b) / res)), int(round((r - l) / res)))
                data = ds.read(
                    [cfg.OB_BAND_HEIGHT, cfg.OB_BAND_PRESENCE], window=window, out_shape=out
                )
            row, col = int(round((top - t) / res)), int(round((l - left) / res))
            slot = Window(col, row, out[2], out[1]).toslices()
            height[slot] = data[0]
            presence[slot] = data[1]
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, height=height, presence=presence)
    with np.load(path) as z:
        return z["height"], z["presence"], transform


def snap_to_grid(bbox, transform):
    """Expand a lon/lat box to whole pixels of a north-up grid, so merging never shifts data."""
    res_x, res_y, x0, y0 = transform.a, -transform.e, transform.c, transform.f
    w, s, e, n = bbox
    return (
        x0 + np.floor((w - x0) / res_x) * res_x,
        y0 - np.ceil((y0 - s) / res_y) * res_y,
        x0 + np.ceil((e - x0) / res_x) * res_x,
        y0 - np.floor((y0 - n) / res_y) * res_y,
    )


def terrain():
    """DEM, water mask and height error estimate on the native 1 arc-second grid."""
    path = cfg.RAW / "copernicus_glo30.npz"
    if not path.exists():
        arrays = {}
        for key in ("DEM", "WBM", "HEM"):
            sources = [rasterio.open(url) for url in cfg.dem_urls(key)]
            try:
                bounds = snap_to_grid(cfg.BBOX, sources[0].transform)
                data, transform = merge(sources, bounds=bounds)
            finally:
                for ds in sources:
                    ds.close()
            arrays[key.lower()] = data[0]
            arrays["transform"] = np.array(transform)[:6]
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **arrays)
    with np.load(path) as z:
        return z["dem"].astype("float32"), z["wbm"], z["hem"], rasterio.Affine(*z["transform"])
