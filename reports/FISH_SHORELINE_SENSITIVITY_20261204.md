# Fish input and inland shores

The atlas's aquatic input is particularly sensitive to the definition of a shore in the former steppe area. Measuring the coastal term's distance to the ocean removes **44.4%** of the land-area-integrated fish input there and **5.6%** elsewhere. Both versions keep the freshwater terms for river length and lake area. At matched town locations in the corrected climate, the sensitivity reduces the input by at least half for **54 of 167** northern sites and **6 of 167** matches elsewhere.

| Area | Median inherited input | Median ocean-only input | Share of total input removed |
|---|---:|---:|---:|
| Former steppe target | 260 | 164 | 44.4% |
| Other land | 314 | 293 | 5.6% |

Inputs are kilograms of dry matter per square kilometer of land per year. Medians give equal weight to foraging grid cells. The final column weights each cell's input by the land area it represents. The 53 cells with zero inherited input have an undefined share and appear gray. The geometry, zonal sea-temperature reference and fish inputs are identical in the two climate variants, so the maps coincide. The comparison town rosters differ. In the original climate, **49 of 163** matched northern sites and **6 of 163** sites elsewhere lose half or more of their local input. Some towns share the same coarser foraging cell.

## What changed in the sensitivity

The inherited FORGE adaptation multiplies a term for distance to the nearest water by a coefficient and a sea-temperature factor. The term includes proximity to large lakes, alongside separate freshwater contributions from nearby channel length and lake area. The sensitivity restricts the distance term to ocean-connected water, using the existing atlas ocean and lake masks. It holds the two freshwater terms, sea-temperature factor and model coefficients fixed. Both versions use the generated river network. The maps show where the original formula draws on inland shores for part of its input, before the model simulates fishing or consumption. [FORGE adaptation](FORAGING_EARTH_20261031.md) · [Earlier check of river lengths](https://github.com/Anton2181/rotclimate/commit/d08cb0c49)

## Earth transfer check

Recompute the original Binford comparison, then change just the distance input. Restrict WorldClim's 5-arc-minute water cells to those whose centers fall inside Natural Earth's 1:10m ocean polygons. Use the same 600 km cap and retain the original nearest-sea temperature and freshwater measure. The original 214-site North American fit and 66-site transfer scores reproduce within the declared numerical tolerance. [WorldClim 2.1](https://www.worldclim.org/data/worldclim21.html) · [Natural Earth ocean polygons](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-ocean/) · [Binford data package](https://cran.r-project.org/package=binford)

| Earth sample | Median absolute log₁₀ density error, inherited → ocean only | Fishing-share rank correlation, inherited → ocean only |
|---|---:|---:|
| North American fit, 214 sites | 0.5044 → 0.5047 | 0.6982 → 0.6983 |
| Other continents, 66 sites | 0.2513 → 0.2510 | 0.7748 → 0.7748 |
| Northern North America, 32 sites within the fit set | 0.4374 → 0.4374 | 0.0022 → 0.0022 |

Only one of the 280 Earth sites has an ocean distance more than 1 km greater than its inherited shoreline distance, with an increase of 18.8 km. This combination of reference sites and raster gives little leverage on the atlas's inland-shore effect. The earlier geographic transfer result still supports the combined model on its original benchmark. It gives little guidance on this distinction. The northern North America subset also gives negligible within-region skill at ranking fishing dependence at these coefficients. The sensitivity measures the aquatic input before catch. Independent fish harvest or diet records near inland lakes, observed at a known geographic scale, would directly test the missing component. [Canadian subsistence fisheries survey](https://doi.org/10.14430/arctic1588)

## Reproduction

```sh
python scripts/earth_fish_shoreline_sensitivity.py --source /path/to/earth-inputs --out /path/to/earth-result.json
python scripts/stage_fish_shoreline_sensitivity.py --stage /path/to/seasonal-contact-stage --out /path/to/fish-shoreline-stage
python scripts/plot_fish_shoreline_sensitivity.py --stage /path/to/fish-shoreline-stage --earth /path/to/earth-result.json --out output/fish_shoreline_sensitivity_20261204
node scripts/check_generated_river_stage.cjs /path/to/fish-shoreline-stage
```

The Earth runner uses the Binford 0.1.0 CRAN archive, WorldClim 2.1 monthly `tavg` and `prec` 5-minute archives, and the Natural Earth 1:10m ocean archive. It requires pyshp, Shapely and rdata in addition to the project's numerical dependencies. The input hashes and named comparisons are in the result and the [declared protocol](../calibration/forager_binford_20261031/ocean_shore_sensitivity_20261204.json). With **Experimental & diagnostics** enabled, open **Foraging → Fish input and inland shores**.
