# What the northern towns can reach year-round

The atlas measures **year-round town catchments** as the number of people who can reach the same town and return within two or four days each way in every modeled month. The CSV also records the number of other towns and the annual marketable cereal in each catchment before transport costs. That cereal counts production above rural needs under the existing labor budgets and Roman marketed-share scenario. Catchments overlap, so adding them would double-count people and grain.

The two transport scenarios use identical towns, terrain, weather and generated waterways. The first uses off-path walking and keeps access to river and sea travel. The second includes drawn roads, ferries, generated tracks and density-related footpaths. This comparison checks how much the result depends on an infrastructure layout that already reflects the campaign. The dashed reporting region follows the painted cold-dry target used in the earlier northern-steppe experiment. It approximates the relevant northern interior and is narrower than all land north of the mountains. Its boundary is absent from the travel and surplus calculations. [Earlier northern climate experiment](NORTHERN_STEPPE_ONLY_20261116.md)

| Earth-corrected catchment | Former steppe target | Elsewhere |
| --- | ---: | ---: |
| Median reachable population, two days each way, terrain and waterways | 16,785 | 14,467 |
| Median reachable population, four days each way, with roads and tracks | 118,984 | 113,730 |
| 90th percentile reachable population, four days each way, with roads and tracks | 160,698 | 321,070 |
| Median other towns in reach, four days each way, with roads and tracks | 2 | 3 |

The raw climate also has a higher median and a lower upper tail in the former steppe target under both transport scenarios and both budgets. The Earth-corrected northern target contains 167 towns. Its largest four-day catchment with roads and tracks reaches about 196,000 residents, compared with about 632,000 at the strongest town elsewhere. The pattern is compatible with a populated region of smaller centers and fewer dominant hubs. It leaves local organization and larger alliances open. The comparison uses all other towns as a descriptive reference and has no matched control for latitude, terrain class, or maritime access.

## What to calibrate on Earth

Use the number of political tiers above the local community as the observed outcome. D-PLACE EA033 distinguishes autonomous communities, one or two tiers, and three or four tiers. These are ordered ethnographic codes. They let a test distinguish local autonomy from a regional hierarchy even where substantial settlements exist. An audit of the pinned D-PLACE release retained 1,154 societies with all four unambiguous codes. Among 57 mobile or semimobile societies with herding coded above agriculture, 46 have at least one tier beyond the local community. Ten have three tiers. Among 778 groups with broadly permanent settlement forms, 275 have no recorded authority above the local community. These are frequencies in the coded sample. [D-PLACE EA033](https://d-place.org/parameters/EA033) · [D-PLACE settlement patterns](https://d-place.org/parameters/EA030)

An Earth fit would reconstruct the same catchments on dated settlement and travel networks, pair them with observed political tiers, and test the relative size of a reachable center, the continuity of routes, and storable surplus. Compare against settlement density and subsistence alone. Hold out entire regions and report uncertainty, allowing for shared cultural histories and changing borders. Dated polity histories would be needed to distinguish a short-lived alliance from durable regional rule. The current diagnostic supplies measurable predictors and leaves the fit and transfer check open.

## Reproduce the staging atlas

Use the paired Release 3 service access stage as `$stage`, a fresh working folder as `$work`, and an unused destination as `$out`.

```sh
python -I scripts/stage_town_catchments.py --stage "$stage" --work "$work" --mode raw
python -I scripts/stage_town_catchments.py --stage "$stage" --work "$work" --mode corrected
python -I scripts/stage_town_catchments.py --stage "$stage" --work "$work" --out "$out"
node scripts/check_generated_river_stage.cjs "$out"
python -I scripts/plot_town_catchments.py "$out" "$out/output/generated_town_catchments_20261203/town_catchments.png"
cp "$out/town_catchments_receipt.json" "$out/output/generated_town_catchments_20261203/"
```

In the atlas, enable **Experimental & diagnostics**, then choose **Administration → Year-round town catchments**.

Run `python scripts/ethnographic_hierarchy_reference.py /path/to/ea-cldf` to reproduce the ethnographic counts. The script checks the hashes of the pinned D-PLACE data and code table. [Pinned release](https://github.com/D-PLACE/dplace-dataset-ea/tree/5aa46eea62815daa283ac67cc757065a1b3be16e/cldf)

[Raw and Earth-corrected maps](../output/generated_town_catchments_20261203/town_catchments.png) · [Build receipt](../output/generated_town_catchments_20261203/town_catchments_receipt.json) · [Ethnographic summary](../output/generated_town_catchments_20261203/ethnographic_hierarchy.json)
