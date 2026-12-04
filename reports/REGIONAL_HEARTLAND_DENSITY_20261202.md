# Regional heartland density at the Domesday scale

The atlas's **Population → Regional heartland density** view applies
the Domesday test's crop-capacity and heartland weighting in 20 × 20 km
blocks. The CSV gives the proposed and existing heartland estimates at
the same resolution. Both patterns use the selected climate's central
endemic population budget. Each block's density uses its land area,
including on coasts and in the smaller map-edge blocks.

![Regional heartland density in raw and corrected climates, using published and generated-river inputs](figures/regional_heartland_density_20261202.png)

The Domesday study scored the crop-capacity version against 336 held-out
20 km blocks in England in 1086. It achieved a Spearman rank correlation
of 0.63. Its estimate of England's total was 0.79 million, below the
study's 1.2–2.6 million comparison range. The atlas supplies the total
and uses its seven lore heartlands for the travel term. The current fine
heartland layer uses a broader settlement index with a related travel
term, including factors such as water access and malaria.

| Input packets | Climate | Supplied people | Regional rank vs existing heartland layer | Share redistributed across blocks |
|---|---|---:|---:|---:|
| Published r71 | Raw | 48.62 million | 0.980 | 4.48% |
| Published r71 | Earth-corrected | 49.60 million | 0.980 | 4.35% |
| Generated-river staging | Raw | 52.34 million | 0.983 | 3.83% |
| Generated-river staging | Earth-corrected | 53.42 million | 0.982 | 3.73% |

Each map has 9,083 blocks containing some land. At all four budgets,
every native cell’s assigned population fits within its modeled annual
crop capacity. The redistribution share is half the sum of changes in
block population divided by the shared total. The river-source pairs
have different budgets inherited from their own Harvest runs. The
redistribution measure compares patterns within each row.

The [protocol](../calibration/population_ledger_20261108/atlas_heartland_regions.json)
was committed in `06b670c2a` before the runs. The weight is crop capacity
times `exp(-D/800 km)`. The cost graph uses the existing atlas forest,
relief, and sea weighting. The nearest available grid step to the
Earth test’s north–south travel spacing is 29.44 km in r71. The
new map intersects underlying land area and assigned population
with the 20 km grid, preserving totals through the aggregation.

- [Blind Domesday evidence](POPULATION_LEDGER_20261108.md)
- [Generated-river staging fingerprints](../output/regional_heartland_density_20261202/staging.json)
- [Published r71 raw regional CSV](../atlases/earth_fit/data/population_heartland_regions.csv)
- [Published r71 Earth-corrected regional CSV](../atlases/earth_fit/data/corrected/population_heartland_regions.csv)
