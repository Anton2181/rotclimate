# Generated channels and settlement water access on Earth

2 December 2026. Adding generated channels changes the historical
settlement water-access signal in opposite directions in the Roman and Han
benchmarks. In Roman dry country, the added channels place much more of the
eligible land close to water, while only two additional recorded towns cross
the 40 km threshold. In Han dry country, six additional recorded seats cross
it, and recorded seats rank closer to channels within their local blocks.

| Dry-land cohort | Eligible sites near a channel, reference → combined | Eligible land near a channel, reference → combined | Mean site percentile within its block, reference → combined |
| --- | ---: | ---: | ---: |
| Roman towns, 159 recorded cells | 50.3% → 51.6% | 15.2% → 26.7% | 62.7 → 55.7 |
| Han administrative seats, 70 recorded cells | 44.3% → 52.9% | 22.0% → 45.5% | 54.4 → 57.2 |

Near means within 40 projected km. The percentile compares each recorded
cell's distance with eligible dry land in its own 99 km block. A larger
percentile means closer to water relative to that local background. Both
absolute access and local ranking are needed because adding channels
automatically decreases or preserves every absolute distance.

The generated-only networks use the same number of channel cells as their
references. Only 44.1% of Roman reference cells and 56.7% of Han reference
cells lie within one grid cell of the corresponding generated network in
the interior. Among all records, the combined network moved the average
local percentile from 54.3 to 53.6 for Rome and from 54.6 to 56.2 for Han.
The [score table](../output/generated_river_access_20261202/scores.csv) includes
all three networks and both cohorts.

![Earth water access comparison](../output/generated_river_access_20261202/earth_river_access.png)

The [protocol](../calibration/roman_benchmark_20261117/generated_river_access.json)
was committed in `3a79fdfdc` before scoring. The runner verifies the archived
inputs and recovers the Natural Earth river and lake-centreline masks from
zero distances. It reproduces both original distance arrays exactly. It
then uses the project's Priority-Flood routing and ranks channels by
upstream area on the fixed 9 km terrain. The combined case keeps the
reference cells and adds novel routed cells equal to 40% of the reference
count. The increment matches the order of magnitude found in the r71
map audit. The 90 km interior buffer reduces immediate window effects.
Drainage area summed over outlets matches the terrain's land area.
Direct pairwise comparisons reproduce all 12 local-percentile scores. A
fresh run reproduces the figure, score table and receipt byte for byte.

The archives supply elevation and aridity. They lack the monthly rainfall
and temperature grids needed to compute routed discharge. This experiment
therefore isolates terrain-only geometry with a fixed channel budget.
Window boundaries can still truncate upstream basins. Natural Earth
describes modern mapped channels, and these previously studied site
catalogues reflect different settlement types and periods. A nearby cell
does not establish water permanence, dependable discharge, or historic use.

This benchmark supports showing generated-channel proximity as a measure of
access to mapped channels. A dependable-water layer needs seasonal
discharge and reference observations matched to channel size and historical
context. The differing Roman and Han results provide no common adjustment
to the settlement water cutoff.

```sh
.venv/bin/python -I scripts/generated_river_access_earth.py \
  --evidence-root /path/to/evidence-checkout --out /tmp/earth-river-replay
```
