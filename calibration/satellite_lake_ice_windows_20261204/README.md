# Satellite lake ice duration

The first-to-last ice span is the inclusive interval from freeze-up start to breakup end at the 10% threshold. The complete ice span runs from freeze-up end to breakup start at the 90% threshold. Both are averages across winters, including zeros for ice-free winters and zeros for the complete span during partial winters. A span can contain interruptions. Ice thickness, winter fishing access, and freight travel require separate observations.

The test used 1,136 lakes with at least 18 seasons with both spans known. Thirty-six complete-ice winters were missing endpoints in the starting sample, and two lakes fell below the season count requirement. The protocol held out each longitude sector in turn. Similarity uses the two shoreline air temperature extrema and surface area. The columns below are per-lake mean absolute errors in days per winter.

| Earth holdout | Lakes | First-to-last mean baseline | First-to-last analogues | Complete mean baseline | Complete analogues |
| --- | ---: | ---: | ---: | ---: | ---: |
| All lakes | 1,136 | 72.5 | 23.4 | 75.8 | 24.6 |
| Warm west | 13 | 96.7 | 57.1 | 98.6 | 12.1 |
| Warm east | 79 | 124.9 | 34.0 | 125.8 | 18.8 |

Under both climate versions, seven of 14 atlas lakes have coverage, including the same four northern lakes. They account for 31.3% of the northern lake area. The largest northern lake has an analogue distance above the cutoff in both climates, and the atlas maps it in gray. Within the covered northern area, original climate matches average 68.0 first-to-last days and 5.7 complete days per winter. Corrected climate matches average 70.5 and 7.9 days. These small differences are below the errors of the Earth transfer test. The atlas CSV also includes the average day count by Earth calendar month for each span.

The map uses the same generated river geometry as the settlement layers. The largest lake's ice history, the connection between ice cover and actual fishing access, and the relation between recurring food and travel constraints and regional institutions remain separate evidence questions.

[LI-CCR dataset](https://doi.org/10.5281/zenodo.24030670) · [Methods](https://doi.org/10.5194/essd-2025-721)

## Reproduction

Build the prior satellite catalogue with **scripts/earth_satellite_lake_ice.py** and stage its atlas layer with **scripts/stage_satellite_lake_ice.py**. Use the source digests in [the prior protocol](../satellite_lake_ice_20261204/plan.json). The status CSV in that release and the status CSV in LI-CCR v3 have the same digest. The v3 phenology member is **LI-CCR/4_Lake_ice_phenology/Lake_ice_phenology.csv**. The inputs to this stage are pinned in [the duration protocol](plan.json).

For a small source download, request inclusive HTTP byte range **42800937221-42805693372** from the [v3 archive endpoint](https://zenodo.org/api/records/24030670/files/LI-CCR.zip/content). That range contains the phenology member's local ZIP header and compressed bytes. Skip the 30-byte local header and its filename and extra fields. Inflate the next 4,755,639 bytes as raw DEFLATE and use the pinned CSV digest to check the result.

    python scripts/earth_satellite_lake_ice_windows.py --reference /path/to/earth_satellite_lake_ice.npz --status /path/to/annual-status.csv --phenology /path/to/Lake_ice_phenology.csv --out /path/to/earth_satellite_lake_ice_windows.json
    python scripts/stage_satellite_lake_ice_windows.py --stage /path/to/satellite-ice-stage --earth /path/to/earth_satellite_lake_ice_windows.json --out /path/to/satellite-ice-windows-stage
    python scripts/plot_satellite_lake_ice_windows.py --stage /path/to/satellite-ice-windows-stage --earth /path/to/earth_satellite_lake_ice_windows.json --out /path/to/figures
    node scripts/check_generated_river_stage.cjs /path/to/satellite-ice-windows-stage
