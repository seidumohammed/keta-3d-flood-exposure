# Keta in 3D: buildings on low ground

A small project that puts building heights and a low-ground screen for Keta, on Ghana's eastern coast, into a 3D web map, using only open data.

![3D map of Keta with buildings on low ground in orange](docs/screenshot.png)

**Live map:** https://seidumohammed.github.io/keta-3d-flood-exposure/

**This is a screening exercise, not a flood model.** The main result is how uncertain the answer is.

## Question

Which mapped buildings in the Keta strip stand on ground below a given water level, and how far can open global data be trusted to answer that?

## Result

10,646 of 10,659 footprints have a terrain value. A building is flagged when its ground is below the water level and linked to the sea or lagoon through other low cells.

| Water level above EGM2008 | Flagged | Terrain 2 m lower than modelled | Terrain 2 m higher |
|---|---|---|---|
| 1 m | 750 (7 %) | 5,816 | 0 |
| 2 m | 2,368 (22 %) | 9,571 | 0 |
| 3 m | 5,816 (55 %) | 10,616 | 750 |

Read the last two columns first. A 2 m shift is well inside the terrain model's specification (below 4 m at 90 % confidence), and it moves the 2 m scenario from no buildings to 90 % of them.

- Allowing for the full 4 m margin, **no** building can be said to be below any of the three levels, and nearly all could be below 2 or 3 m.
- The ground estimate matters as much as the water level. Using the raw terrain cell instead of the local minimum gives 163, 874 and 2,483 buildings below 1, 2 and 3 m (before the link-to-water test).
- If the error is treated as normal and independent from building to building (it is not, since neighbouring errors are correlated), the expected numbers below 1, 2 and 3 m are about 2,700, 4,200 and 5,800.

The pattern (lagoon-side buildings flagged first) is a reasonable place to start field checks. The counts are not a basis for decisions.

## What the map does

- Water level from 0 to 4 m and a terrain error from -2 to +2 m, both in 0.25 m steps.
- A chart of flagged buildings against water level for three terrain cases.
- Colour by low-ground flag, by chance of the ground being below the level, or by height.
- Optional layer of low land cells on the 30 m terrain grid.
- Click a building for its height, footprint, volume, modelled ground, the level from which it is flagged and its OpenStreetMap entry.
- Quick buttons for 1, 2 and 3 m water and for the terrain cases, and a play button that raises the water level.
- Filters by building height and footprint area (these change the counts, chart and CSV), and a draw filter for flagged or not flagged buildings.
- Save the current view as a PNG with its settings and credits, or reset everything.
- Count for the current view, top view and whole-strip buttons, a link that reopens the same view, and a CSV of flagged buildings.

The chance-below colouring assumes a normal terrain error (standard deviation 2.4 m) and ignores whether water can reach the spot.

## Method

1. **Footprints** from OpenStreetMap, fixed to 2026-12-01 so reruns match.
2. **Height**: median of the Open Buildings 2.5D (2023) height pixels inside each footprint, using pixels with presence of 0.34 or more. No qualifying pixel means no height.
3. **Ground**: the lowest land value of Copernicus GLO-30 in a 3 × 3 cell window (about 90 m), skipping water. GLO-30 includes roofs and trees, and the minimum reduces that. It can also lean too low.
4. **Flagging**: ground below the water level, connected to mapped water. Hollows behind higher ground are not flagged.
5. **Error**: the whole terrain is shifted by -2 to +2 m, and LE90 of 4 m is read as a normal error with standard deviation 2.43 m.

[DATA_NOTE.md](DATA_NOTE.md) records the coverage checks and what is known about each source. All numbers are written to [data/processed/summary.json](data/processed/summary.json).

## Limits

- Vertical error in the terrain is larger than the water levels being tested.
- Building heights have no published accuracy for Africa and were not checked on the ground. They affect the 3D view and the volume figure, not which buildings are flagged.
- EGM2008 heights are not tide or surge levels. No waves, rain, drainage, sea defences, erosion or subsidence.
- Footprints may be missing or out of date.
- A building not flagged is not shown to be safe.

## Run it

Python 3.12. No GPU or API key. The first run downloads the study-area data and caches about 9 MB in `data/raw/`.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\pip install -r requirements.txt
```

```powershell
.venv\Scripts\python -m pytest -q
```

```powershell
.venv\Scripts\python -m ketaflood.run
```

```powershell
python -m http.server 5650 --bind 127.0.0.1 --directory docs
```

Then open http://127.0.0.1:5650. The tests use small synthetic inputs and need no network.

## Layout

```
ketaflood/        config, download, heights, terrain and flagging, run
tests/            offline unit tests
data/processed/   summary.json
docs/             static map (MapLibre GL JS and deck.gl from CDN), ready for GitHub Pages
```

## What would make it better

- Compare GLO-30 with spaceborne lidar ground heights (ICESat-2) along tracks that cross the strip, to measure the local bias instead of assuming it.
- A few GNSS-levelled points tied to a tide reference.
- Compare with a terrain model that removes buildings and trees.
- Field or street-level checks of a sample of building heights.

## Data and credits

- Footprints © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. `docs/data/buildings.geojson` is derived from OSM and is shared under the ODbL.
- [Google Open Buildings 2.5D Temporal](https://sites.research.google/gr/open-buildings/temporal/) (CC BY 4.0). W. Sirko et al., arXiv:2310.11622. Contains modified Copernicus Sentinel data.
- Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.
- Basemap: [OpenFreeMap](https://openfreemap.org), © OpenMapTiles, data from OpenStreetMap.
