# Food continuity and contact at towns

The new **Food and contact at towns** atlas layer pairs each town's weakest modeled month of cereal supply with the number of peer towns each reachable on a separate return trip within four days each way. Four views combine 90- and 365-day stores with every-month and best-two-month contact. Both climate versions use the generated river network. The former steppe outline and matched controls enter the summary after the join. The map uses the layer's two measured quantities to display all 1,347 original-climate towns and 1,388 corrected-climate towns.

## Atlas result

The illustrative joint comparison below requires at least 90% of cereal rations in the leanest month and at least three reachable peer towns, under a 365-day store. Four days is a per-leg travel budget. In the seasonal option each of the same peers is accessible in both months of the town's best consecutive window.

| Climate | Contact window | Matched north | Matched elsewhere |
| --- | --- | ---: | ---: |
| Original | Every month | 19/163 | 0/163 |
| Original | Best two months | 84/163 | 5/163 |
| Corrected | Every month | 8/167 | 1/167 |
| Corrected | Best two months | 87/167 | 7/167 |

No matched town meets both conditions at 90 days of storage. At a 50% cereal threshold with 365 days of storage and every-month contact, corrected counts are 14/167 north and 44/167 elsewhere. Original counts are 33/163 and 50/163. The regional ordering changes with the assumed food threshold. The larger reliable peer network elsewhere and the higher modeled ration continuity in the north can pull in opposite directions.

Zero towns in the largest modeled population tenth in either climate meet the illustrative criteria with year-round contact. Of the remaining towns, 20/1,212 meet the conditions in the original climate and 13/1,249 in the corrected climate. The criteria do not identify large centers. The weakest-month calculation inherits demand proportional to town population, the same cereal shipments and the same handling assumptions as the earlier seasonal cereal layer. It does not account for the range of foods and delivery adaptation that can support large settlements. The percentile summary is descriptive and uses all town sizes in each climate.

The resources and travel diagnostics remain separate. The published CSV carries both contact counts, both ration shares, population and matching IDs. The receipt includes one-, three- and five-peer comparisons at three ration thresholds. No town's contact result changes which cereal shipments it receives. The 90- and 365-day store capacities are sensitivity settings.

[Earlier cereal storage analysis](../../reports/SEASONAL_TOWN_CEREAL_20261203.md) · [Earlier northern reach analysis](../../reports/NORTHERN_TOWN_CATCHMENTS_20261203.md)

## Earth check

Test historical polity records for administrative level against baseline settlement scale (largest settlement and settlement hierarchy), documented roads, and public food storage sites. Score each set of predictors on the same records, holding out each macroregion. The table shows lower-bound features and log loss averaged equally across the six regions at four administrative levels.

| Cohort | Polities | Settlement scale | Plus roads | Plus roads and public stores |
| --- | ---: | ---: | ---: | ---: |
| Direct records | 71 | 0.394 | 0.320 | 0.338 |
| Includes inferred records | 125 | 0.362 | 0.312 | 0.329 |

Roads lowered both measures of error across predictor bounds, but only four direct-record macroregions had ten cases. The prespecified standard required five such regions. Adding public storage worsened log loss against roads in both cohorts and either predictor bound. This variable measures the presence of a class of public facilities and supplies neither a storage capacity nor a worst-month food budget. All included polities rely on a documented parent interval for at least one of the variables. The evidence supports neither an order in time nor a transferable political cutoff. Evidence still needed for a direct test includes documented food storage capacity or delivery interruptions, dated transport networks and observed political reach at corresponding times.

[Pinned Polaris workbook](https://raw.githubusercontent.com/Seshat-Global-History-Databank/build_polaris_dataset/55ca5fbc2b563ddbbc1a3413071d4bd243d0a5fa/Polaris2026.xlsx) · [Seshat codebook](https://seshatdatabank.info/sites/g/files/vzsiac1631/files/seshat-databank/documents/media/code-book-4.20.2021.pdf)

## Reproduction

Start from the paired satellite lake ice duration stage. The build checks the atlas and river hashes and each upstream town table against its receipt.

    python scripts/earth_center_support.py --workbook /path/to/Polaris2026.xlsx --out /path/to/earth_center_support.json
    python scripts/stage_center_support.py --stage /path/to/satellite-ice-windows-stage --earth /path/to/earth_center_support.json --out /path/to/center-support-stage
    python scripts/plot_center_support.py --stage /path/to/center-support-stage --earth /path/to/earth_center_support.json --out /path/to/figures
    node scripts/check_generated_river_stage.cjs /path/to/center-support-stage
