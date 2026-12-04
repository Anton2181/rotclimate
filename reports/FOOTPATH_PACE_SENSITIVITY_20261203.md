# How population-based footpaths affect the largest town catchments

The earlier transport experiment found large differences in the upper end of northern and comparison catchments once footpath pace depended on population density. This test compares the full density effect with a weaker one and with a uniform path pace factor at the same atlas-wide mean reference walking cost. The town roster, population, slope, biome, seasonal conditions and generated river and sea routes are identical within each climate.

With uniform pace and the corrected climate, the 90th percentile of four-day catchment population is **130,696** in the former steppe target and **193,066** among matched towns elsewhere. The full density rule widens the gap to **148,294 versus 234,672**. About **72%** of that gap remains under uniform pace. In the original climate, **65%** remains. The dependence of walking pace on population amplifies the difference. A faster network also reveals a gap when the pace factor is uniform.

## Results within four days each way, year-round

| Walking scenario | Corrected climate median north / elsewhere | Corrected climate 90th percentile north / elsewhere | Original climate 90th percentile north / elsewhere |
| --- | ---: | ---: | ---: |
| Off-path reference | 47,869 / 50,559 | 81,713 / 86,225 | 89,739 / 113,274 |
| Uniform path pace | 74,237 / 82,185 | 130,696 / 193,066 | 153,184 / 228,085 |
| Half density contrast | 78,337 / 86,841 | 139,514 / 216,895 | 164,288 / 256,547 |
| Full density contrast | 83,417 / 93,235 | 148,294 / 234,672 | 172,834 / 287,579 |

The corrected climate uses 167 matched pairs and the original climate uses 163. In the corrected climate at two days each way, the corresponding 90th percentiles are about 35,000 versus 34,000 with uniform pace and 40,000 versus 37,000 with full density contrast. The four-day gap concerns the reach of larger regional hubs. It gives little reason to constrain locally viable towns. The reported area still covers only part of the land beyond the mountains. All estimates are conditional on the atlas's population distribution, travel budgets and annual weather.

## Match the total cost before changing the pattern

Calculate the dry reference walking time of every permitted directed land step using the inherited slope and terrain function and no ford charge. The baseline uses the inherited path factor at each endpoint, with the usual edge average. For the zero-contrast case, divide the sum of walking times at a path factor of one by the sum using the inherited pace field. The resulting uniform path factor is **0.7614** in the corrected climate and **0.7585** in the original climate. The 1,907,754 directed land steps in each climate have an equal weight in the reference-time sum.

For the half-contrast case, move each cell's pace halfway toward that uniform value and rescale the resulting field so it has the same mean edge walking time as the baseline. This preserves the direction of the original spatial differences at smaller amplitude. Corrected-climate factors range from **0.6814 to 0.8417** under half contrast. Monthly slope, floods, snow, and all other seasonal effects still enter the travel calculation. The fixed reference cost does not equalize seasonal travel time or the routes that travelers choose. No drawn roads, ferries or generated town tracks are used in these pace scenarios. Generated river and sea routes are available in all four cases.

The off-path reference is a fourth, deliberately slower comparison using the inherited factor of 0.6. It is included to distinguish a faster network overall from making travel selectively faster in denser places. The comparison uses the same matched town groups as the previous experiments. The former steppe boundary only defines the reporting area. [Earlier transport comparison](SETTLEMENT_DERIVED_CONNECTIVITY_20261203.md)

## Earth evidence for walking pace

Wood et al. compared walking formulas against 7,636 modern tracks from England and Wales after filtering for likely walking. Their off-road sample suggests the 0.6 Tobler adjustment applies too large a speed penalty in many of the observed conditions. Terrain obstruction and slope across a hillside also mattered, even when the path itself was fairly level. Better short-section predictions did not produce the same improvement for whole-route estimates. [Wood et al., 2023](https://doi.org/10.1371/journal.pone.0295848)

Campbell, Cutler and Dennison used three field experiments with roughly 100 m transects to model directed slope, ground roughness and vegetation density together. In an Alta, Utah example, their model gave average travel times about 1.5 times the slope-only estimates along the same slope-optimized paths. That is a landscape-specific comparison of models. The observations are useful for distinguishing obstruction and path quality. Neither study measures how settlement density translates into path pace on the regional, historical scale used in the atlas. The uniform and half-contrast choices are counterfactuals, with no numerical parameter transferred from these Earth studies. [Campbell et al., 2024](https://doi.org/10.1038/s41598-024-71359-6)

A practical Earth check could first test travel speed by slope, surface and vegetation on held-out routes. It would then separately check how much of a historical route is likely to follow a passable footpath. The assumed speed gain with increasing population density should be calibrated separately from the political outcome.

## Reproduction

```sh
python scripts/stage_footpath_pace_sensitivity.py --stage /path/to/connectivity-stage --work /path/to/work --mode raw
python scripts/stage_footpath_pace_sensitivity.py --stage /path/to/connectivity-stage --work /path/to/work --mode corrected
python scripts/stage_footpath_pace_sensitivity.py --stage /path/to/connectivity-stage --work /path/to/work --out /path/to/pace-stage
python scripts/plot_footpath_pace_sensitivity.py --stage /path/to/pace-stage --out output/footpath_pace_sensitivity_20261203
node scripts/check_generated_river_stage.cjs /path/to/pace-stage
```

With **Experimental & diagnostics** enabled, open **Administration → Footpath pace and town catchments**. The map shows four-day catchments. The CSV includes all four scenarios at two and four days each way, with matched town IDs, reachable population, other towns and potential marketable cereal before shipping costs.
