"""Study area, data sources and analysis parameters. Everything tunable lives here."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
WEB_DATA = ROOT / "docs" / "data"

# Keta strip between the Gulf of Guinea and Keta Lagoon (lon/lat, WGS84).
BBOX = (0.95, 5.88, 1.02, 5.96)
UTM_EPSG = 32631

# OpenStreetMap is read as it stood on this date, so reruns get the same footprints.
OSM_DATE = "2026-12-01T00:00:00Z"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "keta-3d-flood-exposure (research script)"

# Google Open Buildings 2.5D Temporal, 2023 epoch.
OB_BASE = "https://storage.googleapis.com/open-buildings-temporal-data/v1/geotiffs/1"
OB_TILES = [
    "0214_2023_06_30/tile_k4IovNKtzJc.tif",
    "0214_2023_06_30/tile_JIVcpIRIcCI.tif",
]
OB_BAND_HEIGHT = 2
OB_BAND_PRESENCE = 3
OB_NODATA = -99.0
OB_READ_RES_M = 2.0  # native grid is 0.5 m, effective resolution about 4 m

# Copernicus DEM GLO-30 (surface model, metres above the EGM2008 geoid).
# The study area crosses 1 degree E, so two one-degree tiles are needed.
DEM_TILES = (
    "Copernicus_DSM_COG_10_N05_00_E000_00",
    "Copernicus_DSM_COG_10_N05_00_E001_00",
)
DEM_BUCKET = "https://copernicus-dem-30m.s3.amazonaws.com/"


def dem_urls(layer: str) -> list[str]:
    """layer: DEM, WBM (0 land, 1 ocean, 2 lake, 3 river) or HEM (height error estimate)."""
    folder = "" if layer == "DEM" else "AUXFILES/"
    return [f"{DEM_BUCKET}{name}_DEM/{folder}{name}_{layer}.tif" for name in DEM_TILES]


HEM_NODATA = -32767.0

PRESENCE_THRESHOLD = 0.34  # a modelling choice; sensitivity is reported
PRESENCE_SENSITIVITY = (0.2, 0.34, 0.5)

# Scenario water levels, metres above EGM2008. Not tide, surge or return-period levels.
WATER_LEVELS_M = (1.0, 2.0, 3.0)

# GLO-30 specification: absolute vertical error below 4 m at 90 % (LE90).
# Read as a zero-mean normal error: sigma = LE90 / 1.645.
DEM_LE90_M = 4.0
Z90 = 1.645
DEM_SIGMA_M = DEM_LE90_M / Z90
# Whole-area offsets used to show the effect of an error shared by all pixels.
DEM_OFFSETS_M = (-2.0, -1.0, 0.0, 1.0, 2.0)

# Water levels at which each cell and building is tested for the web map (metres, EGM2008).
# Covers a 0 to 4 m slider together with a terrain offset of -2 to +2 m.
MAP_LEVEL_STEP_M = 0.25
MAP_LEVEL_RANGE_M = (-2.0, 6.0)

GROUND_WINDOW = 3  # cells (about 90 m) for the local land minimum
