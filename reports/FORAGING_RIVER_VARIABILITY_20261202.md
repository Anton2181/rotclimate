# Foraging density variability and generated rivers

The r71 atlas can display **Foraging density variability** under
**Foraging** with **Experimental & diagnostics** enabled. It shows the
standard deviation of annual scenario density divided by its mean over the
final reporting window, usually 50 years. The place card reports the value
and whether population, body fat and resource stocks met the separate
annual-state convergence criterion. The model repeats the same climate
every year. The colors describe the simulation's dynamics. Empirical tests
of annual human population fluctuations would require different data.

The layer uses the stored FORGE fields and adds no simulation assumptions.
Numerical floor years contribute to the coefficient of variation where the
cell also sustains positive density. Cells flagged as unsupported throughout
the window are gray. The r71 map displays the values in its published
packets. On rebuild the same layer reads the packets produced by the
selected river network.

## What changed in the generated-river staging runs

The [declared comparison](../calibration/forager_binford_20261031/river_variability_audit.json)
paired the 16,254 land cells of each published r71 foraging packet with the
corresponding staging packet from the generated-river migration. The
climate bytes, land areas, kernel and run settings, plant and prey inputs,
coastal weight, sea temperature and lake share matched within each pair.
The change in the stored aquatic input matched the freshwater contribution
from the changed river index to packet precision.

| Metric | Raw climate, drawn → generated | Earth-corrected, drawn → generated |
|---|---:|---:|
| Land meeting strict annual-state convergence | 19.71% → 16.36% | 21.05% → 17.34% |
| Land meeting it only with drawn rivers | 3.66% | 4.09% |
| Land meeting it only with generated rivers | 0.32% | 0.38% |
| Median density variability, area-weighted CV | 18.35% → 18.56% | 17.10% → 17.65% |
| Median absolute density change | 0.0047 people/km² | 0.0046 people/km² |
| Scenario population across all cells | 366,466 → 391,440 | 368,677 → 392,022 |
| Fish energy share, population-weighted | 13.19% → 16.36% | 12.97% → 16.15% |

Across both climate pairs, the inherited scale on generated channels added
113 kg of modeled dry matter per km² per year to the land-area-weighted
freshwater input. On corrected-climate land where the convergence flag
changed from yes to no, the median supply increase was 177 kg and the
median absolute CV change was 9.5 percentage points. On land that met the
criterion in both runs, the increases were 10 kg and 0.07 percentage
points for those two statistics. An atlas-wide median therefore gives
limited information about the cells that changed most.

![Foraging convergence, density variability and freshwater food supply changes](../output/foraging_river_variability_20261202/foraging_river_variability.png)

The Binford benchmark supported the adopted density and fish-share model
with Earth river lengths from Natural Earth and kept the 50-year summary
after testing longer windows. It did not score the generated river
resolution or the within-run annual variation. The staged fish supply
change identifies the inherited river-length harmonization as a target for
an Earth comparison at matched resolution before interpreting the increase
as improved calibration. The model, aggregation window and river-scale
parameters stay as defined for the two inputs in this comparison.

- [Earth benchmark](FORAGING_EARTH_20261031.md)
- [Generated-river migration](https://github.com/Anton2181/rotclimate/pull/1)
- [Transition table](../output/foraging_river_variability_20261202/transitions.csv)
- [Input and output hashes](../output/foraging_river_variability_20261202/audit.json)

The [audit script](../scripts/audit_foraging_river_variability.py) accepts
the published atlas and a staging directory with `raw/data` and
`corrected/data` containing the climate and foraging packets.
