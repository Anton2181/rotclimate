# Generated river length at the scale of the Earth foraging benchmark

The atlas's freshwater input uses river length within 25 km. Its inherited
0.5726 multiplier was set for the drawn raster. This comparison asks how
generated channels relate to the Natural Earth 1:10m line lengths used in
the Binford calibration. It uses 1,044 neighborhoods in four Earth islands.

The single development multiplier was **0.1455**. It reduced mean
absolute error across all neighborhoods on both held-out islands. When
scored only where Natural Earth maps a channel, it increased error on
both. Vancouver Island had no line samples in the benchmark's Natural
Earth file, including before the elevation mask was applied. Excluding
Vancouver Island from the development fit raised the multiplier to
**0.2200**. That sensitivity retained the same pattern on the held-outs.

| Held-out island | All neighborhoods | Natural Earth maps a channel | All-neighborhood MAE, inherited → fitted | MAE where mapped, inherited → fitted |
|---|---:|---:|---:|---:|
| Tasmania | 285 | 80 | 0.957 → 0.582 | 0.839 → 1.421 |
| Sri Lanka | 283 | 71 | 1.077 → 0.588 | 0.872 → 1.474 |

Errors are km of river line per 100 km². The generated >15 m³/s network
had zero line length in 16 of Tasmania's 80 mapped neighborhoods and 2
of Sri Lanka's 71. A multiplier leaves those gaps at zero. The test
quantifies sensitivity to available reference coverage and provides
insufficient evidence to change the atlas's foraging multiplier.

![Generated and Natural Earth channels and neighborhood-scale lengths on the four islands](../output/earth_freshwater_river_length_20261202/earth_freshwater_lengths.png)

The [protocol](../calibration/forager_binford_20261031/generated_river_length_transfer.json)
was committed in `369f8a968`. The independent coastline mask was added
in `21e226c44` before scoring when the elevation raster connected Vancouver
Island to neighboring land. Positive-elevation terrain on each main
island was interpolated to square 1.84 km cells. WorldClim monthly
climatology supplied the adopted Budyko–Fu annual runoff calculation.
The atlas's Priority-Flood and accumulation kernels routed that runoff
to the coast. The same 25 km radius and approximately 1 km line-sampling
step applied to both networks at centers on a 15 km land lattice.
Neighborhoods overlap, so the error summaries describe each island's
lattice and carry no independent-sample confidence interval.

The comparison isolates modeled channels above the atlas's 15 m³/s
display cutoff. The fantasy network also retains its drawn river paths.
At this resolution, positive-elevation inland water contributes runoff
along with land. There is no separate lake storage or river-permanence
model. Natural Earth coverage is a mapping convention. The relation
between modeled channel length, fish provisioning and observed diet
remains to be tested directly.

- [Sample data](../output/earth_freshwater_river_length_20261202/samples.csv)
- [Scores, coverage checks, and source hashes](../output/earth_freshwater_river_length_20261202/audit.json)
- [Binford foraging calibration](FORAGING_EARTH_20261031.md)
- [NOAA ETOPO 2022](https://www.ncei.noaa.gov/products/etopo-global-relief-model)
- [WorldClim 2.1](https://www.worldclim.org/data/worldclim21.html)
- [Natural Earth rivers and lake centerlines](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-rivers-lake-centerlines/)

```sh
.venv/bin/python -I scripts/earth_freshwater_river_length.py \
  --cache /path/to/source-cache --out /tmp/earth-freshwater-replay
```
