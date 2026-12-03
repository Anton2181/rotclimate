# Does settlement scale predict political hierarchy across regions?

Adding local settlement scale modestly improves geographic transfer in the full ethnographic sample. The improvement disappears when groups with the large-town or city codes are removed. Adding settlement scale makes the northern Eurasia prediction worse for the higher political tiers. The results leave the staged atlas's political geography as an evidence question.

The test uses D-PLACE EA033 as the outcome and EA202 group population, agriculture, animal husbandry and settlement mobility as the baseline. The additional predictors use EA031, which describes mean local community size for its lower categories and the presence of large indigenous towns or cities for its top categories. The 286 retained observations span 1520–1964. Each required six unambiguous records with exact dates within 25 years of its hierarchy record. Of 1,291 records, 820 lacked an unambiguous value, 73 lacked an exact date, and 112 fell outside the chronology rules. Group population represents society size and may use a different geographic definition than a mapped catchment. [EA033 hierarchy](https://d-place.org/parameters/EA033) · [EA031 local communities](https://d-place.org/parameters/EA031) · [EA202 group population](https://d-place.org/parameters/EA202)

The models hold out each of six broad geographic regions in turn. Training sets determine each fold's feature scaling and coefficients. Both models score the same societies within each comparison. Lower log loss means better probabilities. The primary table weights each geographic region equally, while the independent northern Eurasia test holds out six northern culture areas together.

| Sample and outcome | Group population, subsistence and mobility | With settlement scale |
| --- | ---: | ---: |
| All 286, any tier beyond the local community | 0.413 | 0.398 |
| All 286, three or more tiers | 0.400 | 0.371 |
| 245 without large-town and city codes, any tier | 0.476 | 0.482 |
| 245 without large-town and city codes, three or more tiers | 0.575 | 0.600 |
| Northern Eurasia, 28 societies, any tier | 0.275 | 0.271 |
| Northern Eurasia, 28 societies, three or more tiers | 0.778 | 1.030 |

The added predictors improve four of six regional scores for each outcome in the full sample. Removing the top two EA031 categories also removes 30 of the 42 cases with three or more tiers. That changes the sample as well as removing the urban categories, and makes the restricted test especially small. The 28-case northern holdout is useful as a transfer check and gives a weak basis for a universal threshold. Cross-sectional observations also leave open the distinction between temporary confederations and durable regional states.

The former steppe target has substantial typical catchments and a lower upper tail of large hubs. The new Earth test shows why a rule based only on town or society scale would be a weak way to turn that map into political entities. An Earth test of the actual travel measure requires dated settlements, population or surplus and comparable routes for the same societies. The project already treats ORBIS land travel times as a modeled scenario with assumed speeds. Reusing them here would test agreement with those assumptions. [Northern catchment diagnostic](NORTHERN_TOWN_CATCHMENTS_20261203.md) · [ORBIS review](../calibration/travel_orbis_20261121/decision.md)

## Reproduce the comparison

Use the CSV files from the pinned D-PLACE revision. The script checks their SHA-256 digests and the committed plan. The public results contain aggregate summaries only. [D-PLACE source revision](https://github.com/D-PLACE/dplace-dataset-ea/tree/5aa46eea62815daa283ac67cc757065a1b3be16e/cldf) · [Declared plan](../calibration/earth_hierarchy_settlement_scale_20261203/plan.json)

An independent source join and scikit-learn implementation matched all 56 fitted-model comparisons, including log loss and Brier scores for each holdout.

```sh
python -I scripts/earth_hierarchy_settlement_scale.py /path/to/ea-cldf results.json
python -I scripts/plot_earth_hierarchy_settlement_scale.py results.json geographic_transfer.png
```

[Geographic transfer chart](../output/earth_hierarchy_settlement_scale_20261203/geographic_transfer.png) · [Aggregate results](../output/earth_hierarchy_settlement_scale_20261203/results.json)
