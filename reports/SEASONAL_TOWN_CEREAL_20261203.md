# Seasonal town cereal on the paired Release 3 atlas

The former northern steppe target needs a larger reserve to cover lean periods. In the corrected climate, its median ideal store could supply **325 days of rations**, compared with **299 days elsewhere**, among towns with enough cereal in the annual ledger. The original climate gives 335 versus 301 days. A 365-day store with spoilage leaves a smaller share of northern towns with any lean month than elsewhere among towns with enough annual cereal. This result gives a storage constraint to calibrate. It provides limited evidence for an explanation of the north's lower number of large regional hubs.

## Comparison

| Climate and reporting area | Towns with enough annual cereal | Median minimum lossless store | Towns with a short month, 90-day store | Towns with a short month, 365-day store |
| --- | ---: | ---: | ---: | ---: |
| Corrected, former steppe target | 167 of 167 | 325 days | 167 of 167 | 80 of 167 |
| Corrected, other land | 1,121 of 1,221 | 299 days | 1,120 of 1,121 | 1,089 of 1,121 |
| Original, former steppe target | 163 of 163 | 335 days | 163 of 163 | 78 of 163 |
| Original, other land | 1,095 of 1,184 | 301 days | 1,095 of 1,095 | 1,064 of 1,095 |

Shortfall columns use harvest-timed arrivals and include only towns with enough cereal in the annual allocation. Even arrivals leave none of those towns with a lean month. Using the last tied optimal harvest bin in place of the first gives the same shortfall counts in the table. The corrected north receives 46.8% of its modeled cereal rations with harvest-timed arrivals and a 90-day store, versus 46.7% elsewhere when including towns with annual deficits. With a 365-day store the corresponding shares are 98.9% and 75.6%. Across all other towns, the annual freight calculation already supplies only 76.8% of demand, with shortages concentrated in large towns.

The dashed area is the previous catchment study's former steppe target. It is a historical design footprint and covers only part of the land beyond the mountains. Its boundary has no role in settlement placement, shipments, storage, or shortage.

## Calculation

- Use the exact annual town and farm packets behind *Town cereal supply*. The central Roman scenario retains the reviewed marketed share, town and rural demands, rural consumption priority, available farm labor, source and destination assignments, and four-season directional freight losses. The receipt identifies the generated river network used in hauling and displays that same network in the maps.
- Split each farm's delivered annual cereal into harvest bins using its first optimal boundary in the crop model. Run an alternative using its last optimal boundary. Assign each existing intertown shipment the sending town's harvest mix, subtract the shipments before feeding the sender, and add their delivered amounts one bin later at the destination. The bins stand for equal-length months. All annual flows reconcile with the original town allocations. This rule holds the annual seasonal route mix fixed. It assumes no new monthly freight capacity, harvest handling limit, or route opening on the dispatch date. The even-arrival control uses the same net cereal for each town and spreads it uniformly through the year.
- Stores have room for 90 or 365 days of that town's full modeled cereal allotment and lose 5% of continuously held grain over a year. The year repeats until beginning and ending inventories match. Meals take priority over new storage and excess over the storage cap is recorded as overflow. The minimum lossless store instead solves for the largest cyclic deficit with no spoilage. Towns with insufficient annual cereal have no finite answer. Storage durations and spoilage are assumptions for the comparison and have no archaeological fit.
- A lean month measures shortfall against modeled cereal demand. Other foods, stocks spread across rural households, mobile producers, institutional redistribution, weather variation between years, and monthly decisions to redirect trade are outside this calculation. Counts give equal weight to towns. The regions also differ in settlement size, annual surplus, and freight access, so the aggregate difference does not isolate a climate effect.

The most direct measures for Earth calibration are usable cereal storage per person and the time between deliveries, conditional on crop calendar, remoteness, and the density of successor markets. Include mixed farming and cold forest or forest-steppe analogues. Compare higher-order centers against ordinary towns only after the storage estimates hold up on those analogues. Multi-year harvest reliability is a separate constraint that the repeated-year atlas cannot resolve yet.

## Staging and reproduction

```sh
python scripts/stage_seasonal_town_cereal.py --stage /path/to/paired-catchment-stage --out /path/to/seasonal-stage
python scripts/plot_seasonal_town_cereal.py --stage /path/to/seasonal-stage --out output/seasonal_town_cereal_20261203
node scripts/check_generated_river_stage.cjs /path/to/seasonal-stage
```

The atlas layer **Seasonal town cereal** is under **Food and work**. Both climate variants include four maps and a CSV containing each town's annual allocation, monthly cereal shortfalls, overflow, spoilage, and ideal store size. The figures and receipt are in `output/seasonal_town_cereal_20261203`.
