# Earth analogues for northern settlement and mobility

The former steppe area has many physical analogues in the Earth sample. Under the corrected climate, **95.8% of its land cells** and **149 of 167 town locations** have an environmental distance within the reference range. In the original climate, **97.3%** of former steppe land cells and **147 of 163 towns** do. Similar Earth environments still support several recorded residence patterns. The tested climate-analogue model has too little geographic transfer skill to assign any of those patterns to atlas cells.

## Dated Earth observations

The comparison joins the Ethnographic Atlas's settlement pattern, animal husbandry and agriculture ratings. All three must be unambiguous and dated within 25 years of the settlement observation. The focal year can be 1500–1970. Explicit subcases must agree where present. The join retains 1,180 of the 1,291 societies. It holds out each of six broad regions, then holds out the six northern Eurasian culture areas together in a separate test. Those areas include Northern and Eastern Europe, Middle Asia, Siberia, the Russian Far East and Mongolia. [D-PLACE Ethnographic Atlas](https://github.com/D-PLACE/dplace-dataset-ea/tree/5aa46eea62815daa283ac67cc757065a1b3be16e/cldf) · [Settlement pattern codes](https://d-place.org/parameters/EA030)

| Observed settlement and subsistence pattern | All dated observations | Northern Eurasian holdout |
| --- | ---: | ---: |
| Seasonal mobility or longer movement, livestock coded at 56% or greater | 46 | 4 |
| Seasonal mobility or longer movement, livestock majority not established | 320 | 17 |
| Longer-lived settlement, cultivation coded at 56% or greater | 521 | 18 |
| Other residence, including villages relocated every few years | 293 | 9 |

The seasonal groups include fully mobile, seminomadic and semisedentary communities. They can include seasonal camp moves from a lasting village. People in the longer-lived category include dispersed homesteads and hamlets as well as nucleated settlements. These labels describe the coded community and its subsistence dependence. They give no estimate of household mobility or governing institutions. The 48 northern Eurasian observations are heterogeneous and are a subset of the historical database, with no claim to a population census.

## Geographic transfer

WorldClim 2.1 gives the coldest and warmest monthly means and annual precipitation at a nearby 10-arc-minute land pixel. Coast proximity is represented by distance to the nearest missing-land pixel, including water or a data gap. Both Earth and atlas cap that distance at 500 km. The environmental distance combines the two temperature measures, log annual rain and log distance to that edge. The scales and codebooks were declared before fitting. WorldClim describes 1970–2000 normals. They are a comparison climate and can differ from conditions at the time of the ethnographic observation. [WorldClim 2.1](https://www.worldclim.org/data/worldclim21.html)

The analogue model takes a distance-weighted average across the 24 closest training observations. Equally distant observations share the slots at the cutoff, so file order has no effect on a tie. The reference model predicts the training sample's average frequency. Both models estimate held-out predictions from the other regions. A class qualifies for an atlas frequency map only if its binary log loss improves in the pooled, equal-region-weight and separate northern tests.

| Class | All cases, prevalence → climate analogues | Equal region weight | Northern Eurasia |
| --- | ---: | ---: | ---: |
| Mobile, livestock majority | 0.183 → 0.154 | 0.169 → 0.146 | 0.309 → 0.330 |
| Mobile, other subsistence | 0.777 → 0.819 | 0.688 → 0.869 | 0.668 → 0.874 |
| Longer-lived, crop majority | 0.786 → 0.967 | 0.735 → 0.954 | 0.671 → 0.893 |
| Other residence | 0.572 → 0.577 | 0.629 → 0.607 | 0.494 → 0.437 |

No class qualifies. The livestock-majority mobility class improves over the prevalence reference globally and worsens in the northern holdout. Only four northern cases are in this class. For the entire four-class label, pooled log loss worsens from **1.417 to 1.563**, and northern Eurasian log loss from **1.304 to 1.548**. The result limits a mapping from climate to a single lifeway. It leaves space for a combination of local cultivation, fishing, hunting, herding and seasonal movement where the respective resources support them.

## Atlas coverage

The **Earth climate analogue coverage** layer under **Livelihoods** reports physical similarity. It takes the distance to the 24th Earth observation with similar physical inputs and divides by the 90th percentile of that distance in Earth geographic holdouts. Values through one lie within the reference range. This is a coverage measure relative to the available sample. It has no implication of a correct prediction of mobility. Atlas temperature and rain use a land-only five-cell neighborhood, approximately 18 km, to approximate the Earth climate grid's latitude spacing. The generated rivers appear on both maps. The former steppe outline defines the reported area and the map uses the same physical comparison everywhere.

The layer gives a way to identify where the Earth sample has environmentally similar cases. Better selection among lifeways needs evidence about resources and technology, including aquatic harvest, winter fodder, crop reliability, and mixed economies. An evidence-based mobility model would test those inputs across regions and account for the history of settlement and herding. The political result remains a separate question.

## Reproduction

```sh
python scripts/earth_northern_mobility.py --ethnography /path/to/ea-cldf --climate /path/to/worldclim-archives --out /path/to/earth-run
python scripts/stage_earth_climate_analogue_coverage.py --stage /path/to/town-link-stage --earth /path/to/earth-run --out /path/to/analogue-stage
python scripts/plot_earth_northern_mobility.py --stage /path/to/analogue-stage --earth /path/to/earth-run --out output/earth_northern_mobility_20261203
node scripts/check_generated_river_stage.cjs /path/to/analogue-stage
```

The staged coverage CSV includes the physical inputs and reference-distance ratio for each land cell. Only aggregate Earth results, source provenance and figures accompany the repository changes. The Earth reference records stay in the local run folder.

An independent join reproduced all 1,180 cohort labels. A brute-force distance calculation reproduced the 56 binary scores. The coverage CSVs were checked for full land coverage, regional counts, and sampled environmental distances.
