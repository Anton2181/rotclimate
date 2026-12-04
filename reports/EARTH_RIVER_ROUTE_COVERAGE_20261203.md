# Earth river-route coverage by discharge

The generated-river migration uses the atlas's existing 200 m³/s class to supply candidate waterways to the boat-routing model. At that cutoff, HydroRIVERS comes within 3.68 km of **73.6%** of the length across Stanford ORBIS's 54 modeled upstream route edges. The threshold covers 87.0% of the route length north of 40° N, 55.0% in the Nile cohort, and 38.9% in the other Mediterranean and Near Eastern cohort. All three groups use the same matching distance, equivalent to two native r71 pixels.

![Earth map of modeled Roman river corridors and their coverage at different discharge cutoffs](../output/earth_river_route_coverage_20261203/earth_river_route_coverage.png)

| Minimum discharge | ORBIS route length nearby | HydroRIVERS channel length in the window | Edges with every sample nearby |
| ---: | ---: | ---: | ---: |
| 15 m³/s | 87.7% | 137,827 km | 42 of 54 |
| 50 m³/s | 84.1% | 70,822 km | 41 of 54 |
| 100 m³/s | 81.3% | 47,767 km | 38 of 54 |
| 200 m³/s | 73.6% | 29,341 km | 34 of 54 |
| 400 m³/s | 60.2% | 18,310 km | 28 of 54 |
| 800 m³/s | 43.8% | 10,879 km | 24 of 54 |

Moving from 200 to 100 m³/s adds 7.8 percentage points of modeled route coverage and 63% more candidate channel length. At the stricter 1.84 km matching distance, 200 m³/s covers 66.8% of the modeled distance and every sample on 2 of 54 edges. An average that weights each edge equally gives 73.7% at the primary matching distance and 67.1% at the stricter distance.

## What the comparison measures

ORBIS represents modeled travel corridors. HydroRIVERS supplies a separate river geometry and modeled long-term average discharge. The comparison splits line segments into pieces of at most 750 m, weights their midpoint samples by piece length, and computes the nearest qualifying channel sample using great-circle distance. It includes all 54 positive-duration upstream edges with line samples inside the window. Their in-window lengths sum to 6,807.8 km. Shared corridors contribute to each modeled edge that uses them. One edge has an endpoint absent from the source site-name table and retains its identifier.

River geometry may have changed since Roman times, particularly in deltas. A nearby sample also cannot establish that the waterway follows the same continuous route or has enough depth for a boat. ORBIS supplies positive corridors without a control sample of non-navigable reaches. The cutoff sweep cannot measure the false-positive rate, and the atlas still uses the inherited 200 m³/s scenario. Rebuilding the downstream atlas and validating connectivity, seasonal passage and depth remain open.

## Reproduce

The [frozen protocol](../calibration/river_route_coverage_20261203/plan.json) lists the exact download URLs, filenames and hashes. Download the files under a local source cache using the protocol's relative filenames. The script verifies their hashes before comparison. Run with the project's Python environment and PyShp installed.

```sh
python -I scripts/earth_river_route_coverage.py --source-cache /path/to/inputs --out /path/to/new/output
```

The [coverage table](../output/earth_river_route_coverage_20261203/coverage.csv) contains all six cutoffs and both matching distances. The [route table](../output/earth_river_route_coverage_20261203/routes.csv) carries individual edge results. The [receipt](../output/earth_river_route_coverage_20261203/audit.json) records input and output hashes.

Sources include [Stanford ORBIS](https://orbis.stanford.edu/), [HydroRIVERS v1.0](https://www.hydrosheds.org/products/hydrorivers) and the [Natural Earth land basemap](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-land/).
