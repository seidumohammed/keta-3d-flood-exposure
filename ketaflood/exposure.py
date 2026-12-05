"""Ground elevation and a static low-ground exposure screen with explicit error ranges.

This is not a hydraulic model: no tides, surge, waves, rainfall, drainage or sea defences.
"""

import math

import numpy as np
from scipy import ndimage

from . import config as cfg


def ground_grid(dem: np.ndarray, water: np.ndarray, window: int = cfg.GROUND_WINDOW) -> np.ndarray:
    """Lowest land value in a window around each cell. NaN where the window has no land.

    GLO-30 is a surface model, so roofs and trees raise it. The local minimum reduces that
    effect, at the price of leaning low where the ground really does vary.
    """
    land_only = np.where(water, np.inf, dem)
    low = ndimage.minimum_filter(land_only, size=window, mode="constant", cval=np.inf)
    return np.where(np.isfinite(low), low, np.nan)


def connected_to_water(ground: np.ndarray, water: np.ndarray, level: float) -> np.ndarray:
    """Land cells below level that reach mapped water through other such cells (8-neighbour)."""
    low = ~water & (ground < level)
    labels, _ = ndimage.label(low | water, structure=np.ones((3, 3)))
    wet = np.unique(labels[water])
    return low & np.isin(labels, wet[wet > 0])


def sample(grid: np.ndarray, transform, x, y) -> np.ndarray:
    """Value of the cell containing each point; NaN outside the grid."""
    inv = ~transform
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    col = inv.a * x + inv.b * y + inv.c
    row = inv.d * x + inv.e * y + inv.f
    col, row = np.floor(col).astype(int), np.floor(row).astype(int)
    inside = (row >= 0) & (row < grid.shape[0]) & (col >= 0) & (col < grid.shape[1])
    out = np.full(col.shape, np.nan)
    out[inside] = grid[row[inside], col[inside]]
    return out


def first_wet_grid(ground: np.ndarray, water: np.ndarray, levels) -> np.ndarray:
    """Per land cell, the lowest of levels at which it is below water and linked to it.

    inf where that never happens, and on water cells.
    """
    out = np.full(ground.shape, np.inf)
    for level in sorted(levels):
        out[connected_to_water(ground, water, level) & np.isinf(out)] = level
    return out


def first_connected_level(ground, water, transform, x, y, z, levels) -> np.ndarray:
    """Per point, the lowest of levels at which it is wet and linked to water; else inf."""
    out = np.full(len(z), np.inf)
    # A footprint centre on a mapped-water cell takes its neighbouring land value.
    on_water = sample(water.astype(float), transform, x, y) == 1
    for level in sorted(levels):
        wet = connected_to_water(ground, water, level)
        hit = (sample(wet.astype(float), transform, x, y) == 1) | (on_water & (z < level))
        out[hit & np.isinf(out)] = level
    return out


def probability_below(z: np.ndarray, level: float, sigma: float = cfg.DEM_SIGMA_M) -> np.ndarray:
    """P(true ground < level) when the elevation error is normal with mean 0 and sd sigma."""
    erf = np.vectorize(math.erf, otypes=[float])
    return 0.5 * (1 + erf((level - np.asarray(z, dtype=float)) / (sigma * math.sqrt(2))))


def summarise(z, volume, connected, level: float) -> dict:
    """Counts of buildings below one water level, with the ranges the DEM error allows.

    z: ground elevation per building (NaN = unknown, excluded and counted separately).
    volume: footprint area x height in cubic metres (NaN where height is unknown).
    connected: {offset_m: bool per building}, below the level and linked to water
    after adding that offset to the whole terrain.
    """
    z = np.asarray(z, dtype=float)
    known = np.isfinite(z)
    zk = z[known]
    margin = cfg.Z90 * cfg.DEM_SIGMA_M
    central = connected[0.0] & known
    return {
        "level_m": level,
        "buildings_with_elevation": int(known.sum()),
        "below": int((zk < level).sum()),
        "below_and_connected": int(central.sum()),
        "connected_by_dem_offset": {
            f"{k:+.0f}": int((v & known).sum()) for k, v in sorted(connected.items())
        },
        "below_even_if_dem_reads_4m_low": int((zk + margin < level).sum()),
        "possibly_below_if_dem_reads_4m_high": int((zk - margin < level).sum()),
        "expected_below_normal_error": round(float(probability_below(zk, level).sum())),
        "built_volume_connected_m3": round(float(np.nansum(np.asarray(volume)[central]))),
    }
