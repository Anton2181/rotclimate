# Satellite lake ice analogues

The satellite record provides climate and size analogues for **8 of 14 atlas lakes** in the corrected climate and **7 of 14** in the original climate. Four lakes in the former steppe area have coverage in both climates, accounting for **31% of its lake surface**. The largest northern lake lies outside the coverage range.

| Climate | Ice-free winters | Partly frozen winters | Completely frozen winters |
|---|---:|---:|---:|
| Corrected | 14.9% | 61.0% | 24.1% |
| Original | 18.9% | 62.6% | 18.5% |

These are averages of recorded Earth analogue frequencies, weighted by lake area for the four covered northern lakes. Partial ice is the most common outcome in both comparisons. The underlying data measure annual ice status. An annual classification says little about how long an ice cover lasts or whether it prevents or enables fishing.

## What changed in the Earth benchmark

The prior freeze-up and breakup comparison used repeatedly freezing lakes from the NSIDC station archive. It had no climate support for the atlas lakes, whose summers were warmer. The expanded comparison uses LI-CCR annual statuses from gap-filled MODIS observations, with 22 winters starting in 2002 through 2023. It includes **1,138** northern lake locations from 100 to 100,000 km², including **92** whose warmest monthly mean is at least 23°C. Within the warm set, about **19%** of lake winters are ice-free, **30%** partly frozen and **50%** completely frozen. The annual status CSV is identical in archive versions 2 and 3. Their corresponding GeoPackage entries have the same size and CRC. [LI-CCR data and definitions](https://doi.org/10.5281/zenodo.18205988) · [Later LI-CCR release](https://doi.org/10.5281/zenodo.24030670) · [Earlier ground-observation check](EARTH_LAKE_ICE_TIMING_20261204.md)

For each lake, find the shoreline point nearest the center of the water feature and average WorldClim air temperature over land within 25 km. Compare the coldest and warmest monthly means, each scaled by 5°C. The area-aware comparison adds log₁₀ lake area. Average observed frequencies among the 12 closest lakes, weighting any tie at the cutoff equally. Atlas temperatures use the same search radius and a shore pixel nearest the lake center. This advances both geographic coverage and shoreline alignment. It uses 1970–2000 Earth climate normals with 2002–2024 ice seasons, a time offset in the reference inputs. [WorldClim 2.1](https://www.worldclim.org/data/worldclim21.html) · [Declared calibration protocol](../calibration/satellite_lake_ice_20261204/plan.json)

| Geographic evaluation set | Lakes | Training frequency | Air temperature | Air temperature and area |
|---|---:|---:|---:|---:|
| All lakes | 1,138 | 0.231 | 0.164 | 0.161 |
| Warm lakes | 92 | 0.861 | 0.473 | 0.470 |
| Warm west | 13 | 1.059 | 0.628 | 0.624 |
| Warm east | 79 | 0.828 | 0.448 | 0.445 |

Scores are mean multiclass Brier errors, with lower values indicating better predictions of the three statuses. The training-frequency reference gives every held-out site the other sector's average. The warm western sample is small, and lake area adds only a modest gain to air temperature at these tested settings. The climate coverage ratio divides the 12th-neighbor distance by its Earth holdout 90th percentile. The atlas displays observed frequencies only through a ratio of one.

The result supports a range of winter conditions around some of the northern lakes. Season timing, usable shore access, and fishery methods remain distinct calibration questions. The earlier catch-storage comparison still uses its declared air-temperature sensitivity. A partially frozen lake can offer open water and ice during the same winter, or at the same time in different parts of the lake. [Seasonal catch and storage](SEASONAL_LAKE_CATCH_STORAGE_20261204.md)

## Reproduction

```sh
python scripts/earth_satellite_lake_ice.py --archive /path/to/Lake_ice-cover_status_of_each_year.zip --climate /path/to/wc2.1_5m_tavg.zip --out /path/to/earth_satellite_lake_ice.json
python scripts/stage_satellite_lake_ice.py --stage /path/to/lake-ice-coverage-stage --earth /path/to/earth_satellite_lake_ice.json --out /path/to/satellite-ice-stage
python scripts/plot_satellite_lake_ice.py --stage /path/to/satellite-ice-stage --earth /path/to/earth_satellite_lake_ice.json --out output/satellite_lake_ice_20261204
node scripts/check_generated_river_stage.cjs /path/to/satellite-ice-stage
```

The Earth runner requires GDAL's `ogr2ogr` to derive area and shoreline locations from the pinned GeoPackage. The JSON records the archive hashes and scores, and the runner writes the evaluation vectors beside it. With **Experimental & diagnostics** enabled, open **Foraging → Satellite lake ice analogues**. The views show coverage, at least some ice, and complete ice. Both climates display the generated rivers. The CSV gives the three status frequencies and shoreline inputs per atlas lake.
