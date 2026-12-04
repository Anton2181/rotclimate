# Lake harvest near shores

Lake fishing is a plausible local resource in the former steppe area. Under the Finland reference rate, **19 of 167** matched northern towns in the corrected climate sit in cells that receive any modeled lake catch, compared with **2 of 167** matched towns elsewhere. The original climate's rosters give **20 of 163** and **2 of 163**. Lake resources concentrate along a few inland shores and leave much of the northern town network far from the modeled lake catch.

| Earth reference rate, kg of whole fish/ha of water/year | Allocated to all shores, tonnes/year | Allocated to the former steppe area, tonnes/year |
| ---: | ---: | ---: |
| 2.8 | 8,122 | 5,407 |
| 7.4 | 21,466 | 14,291 |
| 13.0 | 37,711 | 25,106 |

These are scenarios for the map's roughly 30,038 km² of inland water. About 96.6% of that area has a land cell within the allocation distance and can contribute. About two-thirds of the allocated harvest goes to land inside the former steppe outline. The two climates display the same maps because the scenarios share geography and reference rates.

## Earth catch rates

Lymer and colleagues report mean yields of **2.8 kg/ha/year** from 40 North American lakes and **13.0 kg/ha/year** from 30 European lakes after screening the compiled data for outliers. For a third reference, Finland reported about 5.0 million kg in commercial inland catch and 20.536 million kg in recreational inland catch in 2024. The combined catch across Finland's 34,500 km² of freshwater rounds to **7.4 kg/ha/year**. The national denominator includes lakes and rivers as well as waters with little fishing. The three rates give examples of recorded catch under different fisheries and management regimes. They do not form a confidence interval or calibrate individual lakes in the atlas. [Lake yield compilation, Table 2](https://repository.library.noaa.gov/view/noaa/36123/noaa_36123_DS1.pdf#page=87) · [Finnish 2024 catch](https://www.luke.fi/en/statistics/fish-catch-and-production-statistics-discontinued/fish-catch-and-production-2024) · [Finnish freshwater area](https://toolbox.finland.fi/wp-content/uploads/sites/2/2024/09/finland-in-figures-2024.pdf#page=39)

## Allocating a fixed resource

Each mapped inland water pixel contributes its area times the selected catch rate. The whole contribution is divided evenly among land pixels within 25 km. A water pixel outside that distance leaves its contribution unallocated. The radius follows the earlier foraging comparison's geographic neighborhood. It is a straight-line distance and assumes neither a mapped boat route nor a single fishing territory. The calculation then area-averages deliveries to the foraging grid and verifies that the delivered mass equals the amount released by eligible water pixels. At matched town locations it reports the surrounding cell's allocated catch density, not town households' actual catch or an independent claim on the lake.

The mass represents whole fish in wet weight, and the scenario does not convert it to calories or resident population. It omits seasonality, nutrient status, depth, salinity, fisheries technology and access by route. The freshwater mask distinguishes enclosed water from the map's outer ocean. Field measurements of production and fishing pressure would support finer differentiation among lake types. [Earlier fish shoreline sensitivity](FISH_SHORELINE_SENSITIVITY_20261204.md) · [Observed harvest versus production in Wisconsin lakes](https://doi.org/10.1073/pnas.1913196116)

## Reproduction

```sh
python scripts/stage_lake_harvest.py --stage /path/to/fish-shoreline-stage --out /path/to/lake-harvest-stage
python scripts/plot_lake_harvest.py --stage /path/to/lake-harvest-stage --out output/lake_harvest_20261204/lake_harvest_both.png
node scripts/check_generated_river_stage.cjs /path/to/lake-harvest-stage
```

With **Experimental & diagnostics** enabled, open **Foraging → Lake harvest near shores**. The CSV includes all three scenarios, represented land area, and the allocated water area per square kilometer of land. Generated rivers appear on all three maps.
