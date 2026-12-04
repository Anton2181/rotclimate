# Town catchments before the drawn road network

This stage compares four ways a town can reach other towns through every modeled month. It adds population-based footpaths and a mesh of town-to-town tracks to the two earlier comparisons. The original and corrected climates use their own existing town rosters. Within each climate, all four networks hold the towns, population, weather, coast, ports, and generated river geometry fixed.

With generated town tracks and the corrected climate, a typical northern town reaches **119,333** people, versus **106,505** among its matched towns. The difference is in the upper end. The 90th percentile reaches **159,879** people in the north and **266,682** elsewhere. Most of this upper-end gap already appears when the model adds only population-based footpaths. The current network increases the gap further. The report's north is the former steppe target, a smaller area than the whole northern interior.

## Results within four days each way, year-round

| Transport network | Corrected climate median north / elsewhere | Corrected climate 90th percentile north / elsewhere | Original climate 90th percentile north / elsewhere |
| --- | ---: | ---: | ---: |
| Terrain and waterways | 47,869 / 50,559 | 81,713 / 86,225 | 89,739 / 113,274 |
| Population-based footpaths | 83,417 / 93,235 | 148,294 / 234,672 | 172,834 / 287,579 |
| Town-to-town tracks added | 119,333 / 106,505 | 159,879 / 266,682 | 180,493 / 312,438 |
| Current roads and tracks | 118,984 / 114,114 | 160,698 / 361,126 | 180,493 / 368,526 |

These are percentiles of the respective groups. The corrected run matches 167 northern towns with 167 towns elsewhere. The original run uses 163 pairs. Under generated tracks, the median town reaches two other towns in both groups and climates. With the current roads and tracks, the median reaches two in the north and three elsewhere. Local travel could support ordinary towns throughout the study area, while the largest regional hubs appear less often under the modeled population and transport pattern.

## Network scenarios

| Network | Land travel |
| --- | --- |
| Terrain and waterways | Off-path walking, with generated river and sea travel |
| Population-based footpaths | The inherited smooth density-to-pace relationship, with generated river and sea travel |
| Town-to-town tracks added | The same footpaths plus reversible local land links generated from town locations |
| Current roads and tracks | The existing drawn roads, ferries, associated tracks, and footpaths |

Local tracks follow the existing relative-neighborhood rule. Two towns can be linked if a reference walk takes four days or less, charging the slower direction for each step, and there is no third town closer to both along that graph. The reference walk uses slope, biome, population-based footpaths, and ford costs based on the generated river network. The route follows the least-cost eligible path on land. Rivers and the sea are available in the travel calculations each month, so water routes still offer alternatives to the new tracks. Town coordinates are treated equally, including existing marked locations. The rule uses no ferry, road, marked claim, or northern label. It produces 1,804 links in the corrected climate and 1,733 in the original climate.

Monthly travel uses the atlas's existing track speed, terrain, wind, mud and flood calculations. A cell counts if someone can travel to the same town and return within the per-leg budget in every monthly snapshot. The route can vary by season. Catchment totals count rural and town residents once within each town's catchment. These regions can overlap. The monthly study does not estimate commercial volumes, maintenance, cooperation or political authority.

The matched groups reuse every pair in the earlier same-inventory comparison. This keeps the geographical and climate comparison identical across networks. The former steppe target defines which towns are reported as northern. It covers only part of the land beyond the mountains. [Matching methods](MATCHED_NORTHERN_TOWN_CATCHMENTS_20261203.md)

## Earth calibration and scope

The track speed, off-path walking function and seasonal transport rules inherit the staged atlas assumptions. The track links are a sensitivity run without a historical fit to when paths formed or how many persisted. The earlier geographic fit compared reach over the attested Roman roads and over Han source settlements, with no Han road data. That comparison did not validate track formation. Seshat road records likewise concern polity-built or polity-maintained infrastructure and lack dates that establish a clean adoption sequence. [Earth control comparison](EARTH_CONTROL_20261106.md) · [Earth road chronology](EARTH_ROADS_AND_ADMINISTRATIVE_TIERS_20261203.md)

The population-based path rule is an important assumption for interpreting the northern result. It makes walking faster where the model already puts more people, through a smooth curve that reaches halfway between off-path and on-path at 20 people per square kilometer. The curves here suggest fitting both local travel speed and the spatial distribution of reachable people before treating a shortage of large hubs as independent evidence of political decentralization. A larger connected catchment is a candidate predictor of administration. Its effect on real political hierarchy remains to be tested.

## Reproduction

```sh
python scripts/stage_settlement_derived_connectivity.py --stage /path/to/matched-stage --work /path/to/work --mode raw
python scripts/stage_settlement_derived_connectivity.py --stage /path/to/matched-stage --work /path/to/work --mode corrected
python scripts/stage_settlement_derived_connectivity.py --stage /path/to/matched-stage --work /path/to/work --out /path/to/connectivity-stage
python scripts/plot_settlement_derived_connectivity.py --stage /path/to/connectivity-stage --out output/settlement_derived_connectivity_20261203
node scripts/check_generated_river_stage.cjs /path/to/connectivity-stage
```

With **Experimental & diagnostics** enabled, open **Administration → Town catchments by transport network**. The map shows four-day catchments. The CSV includes all four scenarios at two and four days each way, with matched town IDs, reachable population, other towns and potential marketable cereal before shipping costs.
