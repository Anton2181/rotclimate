# Earth lake ice timing and atlas climate coverage

The degree-day model predicts typical freeze-up and breakup dates better than a monthly freezing-air cutoff on Earth. Across 330 sites that all three models can score, mean absolute endpoint error falls from **25.0 to 10.2 days**. The different result for total ice duration matters. Interpolated daily air predicts duration with **13.6 days** of mean error, compared with **15.6 days** for the degree-day dates. Improvement in timing can shift both endpoints together.

All **14 atlas lakes** fall outside the reference climate range in both climates. The warmest monthly means at northern atlas lakes are approximately **26–27°C**, compared with a maximum of **22.7°C** across the Earth lakes in the scored cohort. All atlas lakes therefore appear in the coverage layer with ratios above one. The downloadable comparison gives their temperatures and degrees of mismatch. Their ice-date fields are undefined.

## What the Earth check measured

The NSIDC archive supplies **6,819 unambiguous paired winters** at 335 lake observation sites in North America, Europe and Asia, spanning the ice seasons starting from 1970 through 1999. Each accepted site has at least ten paired seasons. Freeze-up and breakup are measured as median days from the August 1 start of the ice year. The cohort describes repeatedly freezing lakes. The source records include limited observations of winters without ice, which fall outside this endpoint test. WorldClim air temperature represents land centers within 25 km of each site's location. [NSIDC ice dates](https://doi.org/10.7265/n5w66hp8) · [WorldClim 2.1](https://www.worldclim.org/data/worldclim21.html)

The monthly baseline dates the ice season from the beginning of the first bin with freezing mean air to the end of the last one. The daily baseline applies a zero-degree cutoff to an interpolated climate-normal curve. The delay model lets accumulated cold pass a fitted threshold before freeze-up. Another threshold uses warmth after the coldest day to date breakup. Each threshold comes from independent training continents. All three are compared on the sites where each returns an ice season.

| Earth holdout | Sites with common estimates | Monthly-air endpoint error | Interpolated-air endpoint error | Degree-day endpoint error |
|---|---:|---:|---:|---:|
| North America | 179 / 179 | 22.1 days | 21.2 days | 10.5 days |
| Europe | 121 / 126 | 29.0 days | 25.4 days | 9.3 days |
| Asia | 30 / 30 | 26.1 days | 25.1 days | 12.3 days |
| Pooled | 330 / 335 | 25.0 days | 23.1 days | 10.2 days |

Freeze-up error falls from **22.0 to 11.4 days**, and breakup error from **28.0 to 9.0 days**. The delay model returns no paired dates at five European sites where the monthly reference returns both. The geographic protocol preserves that coverage difference in the result. It tests typical dates conditional on regularly observed ice, with no inference about ice thickness, fish harvest, or the probability of an ice season in a particular year. [Declared benchmark protocol](../calibration/lake_ice_timing_20261204/plan.json)

## Atlas coverage

For each lake, average the climate model's interpolated air temperatures across its enclosed surface. Compare the coldest and warmest monthly means with the Earth sites in the same two-dimensional temperature space. The coverage ratio is the distance to the fifth closest observed site divided by **4.93°C**, the 90th percentile of that distance in Earth geographic holdouts. Values through one indicate that there are nearby analogues by this test. The atlas lake temperature field is averaged across water, while the Earth reference uses nearby land cells. The colors indicate climatic similarity to the observed cohort.

The nearest northern lakes are still about **1.14×** the reference distance in both climates. A stronger benchmark would include lakes with warmer summers and intermittent ice, and compare air temperature estimates on the same geographic footprint. This leaves the previous freezing-air catch interruption as a storage scenario. [Seasonal lake catch and storage](SEASONAL_LAKE_CATCH_STORAGE_20261204.md)

## Reproduction

```sh
python scripts/earth_lake_ice_timing.py --ice /path/to/nsidc-files --climate /path/to/worldclim --out /path/to/earth_lake_ice_timing.json
python scripts/stage_lake_ice_timing.py --stage /path/to/seasonal-lake-catch-stage --earth /path/to/earth_lake_ice_timing.json --out /path/to/lake-ice-coverage-stage
python scripts/plot_lake_ice_timing.py --stage /path/to/lake-ice-coverage-stage --earth /path/to/earth_lake_ice_timing.json --out output/lake_ice_timing_20261204/lake_ice_coverage.png
node scripts/check_generated_river_stage.cjs /path/to/lake-ice-coverage-stage
```

The runner reads the published freeze/thaw and physical-characteristics CSVs and the 5-arc-minute WorldClim mean-air-temperature archive. The Earth result includes a local NPZ of the evaluation vectors beside the JSON. With **Experimental & diagnostics** enabled, open **Foraging → Lake ice climate coverage**. Both climates display the generated rivers.
