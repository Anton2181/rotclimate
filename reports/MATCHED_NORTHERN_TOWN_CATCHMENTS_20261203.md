# Comparing northern towns with similar towns elsewhere

The corrected climate's typical northern town reaches about as many people as its closest comparisons. The apparent shortage of large catchments changes when the comparison uses generated town locations on both sides. With terrain and waterways alone, the 90th percentile is **81,713** people in the former steppe target and **86,225** elsewhere. Matching on climate and terrain while including premarked towns in the comparison raises that second figure to **149,889**. With the full road and track network, the 90th percentile stays much lower in the north even when both sets use generated sites (**160,698 versus 361,126**).

## Four days each way, year-round

Each northern town is paired with a different town outside the former steppe target. These results use the comparison with the same town inventory category. Every northern town in this study used a generated location, so the controls were generated locations too.

| Climate and transport | Pairs | Median north / comparison | 90th percentile north / comparison |
| --- | ---: | ---: | ---: |
| Corrected, terrain and waterways | 167 | 47,869 / 50,559 | 81,713 / 86,225 |
| Corrected, roads and tracks included | 167 | 118,984 / 114,114 | 160,698 / 361,126 |
| Original, terrain and waterways | 163 | 69,908 / 50,562 | 89,739 / 113,274 |
| Original, roads and tracks included | 163 | 135,928 / 116,968 | 180,493 / 368,526 |

In the corrected atlas with roads and tracks, northern towns can reach a median of two other towns on a year-round four-day round trip, compared with three among their matches. Their 90th percentile for reachable marketable cereal before shipping costs is about **119,000 person-years**, versus **116,000** in the comparison. The equivalent figures measure potential cereal before shipping against a standard yearly ration. They do not measure reserve stocks, resident population, or institutional revenue.

These comparisons leave a role for how settlements are connected. In the corrected climate, matching inventory categories makes most of the terrain-only difference in the 90th percentile disappear. The maximum remains higher among controls, and the original climate still shows a moderate 90th-percentile difference without roads. The larger gap occurs with the current network and may reflect already-developed infrastructure, its interaction with the settlement distribution, and geography at scales larger than the match. Premarked towns remain on the transport network and count among the populations and towns reached from generated sites. The results cannot establish whether routes preceded regional institutions or were built by them.

## Pair selection

All four specifications use one-to-one assignment, maximize the number of eligible pairs, and then minimize the mean squared feature gaps expressed as fractions of the allowed differences. The assignment never sees reachable population, crop output, claims or political tiers. The default eligibility requires no more than 4° latitude, 400 m elevation, 350 m relief within 15 km, 100 km distance to standing water and 35 km distance to a large generated river. Water distances are capped at 250 km for standing water and 70 km for rivers before comparison. The river class uses the atlas's existing discharge-based size threshold.

The second specification also checks the coldest month's temperature within 5 °C, 900 degree-days above 5 °C, and roughly a factor of two in annual rainfall. Degree-days use monthly mean temperature. The third tightens all limits to 75% of their original values. The fourth uses the ordinary climate limits and requires both towns to share the same inventory category, generated or premarked. The maps show the fourth specification. The CSV gives the pairs, feature differences, and outcomes for all specifications and for two- and four-day budgets.

All specifications pair every study town, though the differences between matched sites remain material. Under the corrected climate and same-category specification, median pairs are 717 km apart and differ by about 1.49° in latitude, 55 m of local relief, 21 km in clipped standing-water distance and 1.42 °C in the coldest month. The limits are comparison choices and were not fitted to historical settlement data. The former steppe outline defines the reporting contrast. It neither constrains settlements nor changes any route. The region is smaller than the full area beyond the mountains. These are descriptive comparisons within a spatially correlated model.

For Earth calibration, compare historically dated catchments against the number of political tiers above the local community. Separate access based on terrain and generated or observed waterways from road links that were already present before the political outcome was recorded. Test whether the largest reachable towns remain connected through the year and whether large hubs appear without conditioning on a prior polity map. The current cross-sectional atlas cannot distinguish which came first.

## Reproduce the staging atlas

```sh
python scripts/match_northern_town_catchments.py --stage /path/to/seasonal-stage --out /path/to/matched-stage
python scripts/plot_matched_northern_town_catchments.py --stage /path/to/matched-stage --out output/matched_town_catchments_20261203
node scripts/check_generated_river_stage.cjs /path/to/matched-stage
```

With **Experimental & diagnostics** enabled, open **Administration → Comparable town catchments**. The map colors compare each northern dot with its own match. The table above compares distributions across all pairs.
