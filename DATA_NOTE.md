# Data note: does open data cover Keta?

Checked on 5 December 2026. Study area: 0.95 to 1.02° E, 5.88 to 5.96° N, the strip between the sea and Keta Lagoon (the Keta, Dzelukope and Vodza area).

## Short answer

Yes for footprints, building heights and terrain. Coverage is good enough to draw a 3D town. The terrain is **not** accurate enough to say which buildings would flood.

## What was found

| Layer | Source | Coverage over the study area | Licence |
|---|---|---|---|
| Footprints | OpenStreetMap, as of 2026-12-01 | 10,659 buildings | ODbL |
| Height | [Open Buildings 2.5D Temporal](https://sites.research.google/gr/open-buildings/temporal/), 2023 | two tiles (UTM 31N), read by window over HTTPS | CC BY 4.0 or ODbL |
| Terrain | [Copernicus DEM GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) | two tiles (E000 and E001, the area crosses 1° E) | free, attribution required |
| Water | Water body mask shipped with GLO-30 | sea and lagoon mapped | as above |

## Building heights

- The dataset is a 4 m effective resolution product (delivered on a 0.5 m grid) estimated from Sentinel-2 images.
- Its published mean absolute height error is **1.5 m, evaluated only in North America, Europe and Japan**. There is no published figure for Africa. For buildings of one or two storeys, 1.5 m is large.
- 9,050 of 10,659 footprints (85 %) contain at least one pixel with building presence of 0.34 or more. The rest have no height.
- Median height per footprint: 10th percentile 2.2 m, median 3.4 m, 90th 4.7 m, 99th 6.5 m.
- The presence threshold changes the answer a little: median height is 3.09 m at 0.2, 3.38 m at 0.34 and 3.69 m at 0.5. The threshold is my choice. The scores are not calibrated probabilities.
- 74 % of detected building pixels lie within 4 m of an OSM footprint. This is agreement between two sources, not accuracy for either.
- Only 28 footprints carry a `building:levels` tag. Those tagged 2 levels (6) have a median height of 6.4 m, the one tagged 1 level 3.3 m, and those tagged 0 (21) 3.7 m. This is far too few to validate anything.
- **No height was checked on the ground.**

## Terrain

- GLO-30 is a **surface** model: roofs and trees are in it. It is not bare ground.
- Heights are metres above the EGM2008 geoid. I have not established how that surface relates to mean sea level or tide levels at Keta.
- Source radar data were acquired mainly in 2011 to 2015. Keta's coast has a history of erosion, so some land may have changed since.
- Specification: absolute vertical error below 4 m at 90 % confidence (LE90), relative error below 2 m on gentle slopes. This is a global specification, not a measurement at Keta.
- The per-pixel height error layer has a median of 0.54 m over land here. I did not use it as the uncertainty, because I have not verified which error sources it includes.
- Half of the land cells (local minimum, see the README) are below about 1.5 m and 95 % are below 3.7 m. The vertical error is as large as the relief.

## Not checked

- Ground control, tide gauge, GNSS or local survey data.
- Other terrain models (for example FABDEM, which removes buildings and trees, under a non-commercial licence).
- Google Open Buildings v3 polygons as a second footprint source.
- OpenStreetMap completeness against recent imagery.

## Why Keta and not central Accra

Both have dense OSM coverage (a count over central Accra returned about 57,600 building ways). Keta is a narrow, low strip between sea and lagoon, small enough to process on a laptop without a GPU. The trade-off is that its buildings are low, so the 3D view has little height variety.

## Attribution

- © OpenStreetMap contributors.
- W. Sirko et al., *High-Resolution Building and Road Detection from Sentinel-2*, arXiv:2310.11622. Contains modified Copernicus Sentinel data.
- Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.
