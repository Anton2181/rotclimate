# Cereal supply on the Release 3 town roster

The **Town cereal supply** layer distinguishes towns fed from their own freight hinterlands, towns that need imports from other towns, and towns with a cereal shortfall. Its CSV lists annual cereal need, deliveries, imports and exports for each town and scenario. Circle size follows the modeled town population.

The build uses the paired Release 3 climate, cereal, population and market stage. Each cell reserves its rural cereal ration before selling a share of the surplus. Annual labor and peak reaping budgets constrain production. Merchants bring grain to the cheapest reachable town in each of four seasons. Towns use local deliveries first and export surplus along the least costly feasible links. The 270 road-km equivalent limit and the 39.2% marketed share come from the existing calibration on Roman towns with Egypt excluded. The 10% marketed share and the 300-hour labor run are sensitivities. [Wider grain model](SETTLEMENT_WIDE_SUPPLY_20261113.md)

| Town density and cereal assumptions | Raw rations supplied | Earth-corrected rations supplied | Earth-corrected towns short |
| --- | ---: | ---: | ---: |
| Sliding density, Roman marketed share, 600 field hours | 78.40% | 77.93% | 100 |
| Sliding density, 10% marketed, 600 field hours | 29.05% | 28.68% | 451 |
| Sliding density, Roman marketed share, 300 field hours | 31.55% | 31.06% | 434 |
| Flat density, Roman marketed share, 600 field hours | 99.94% | 99.98% | 1 |
| Flat density, 10% marketed, 600 field hours | 83.28% | 83.23% | 193 |
| Flat density, Roman marketed share, 300 field hours | 87.94% | 88.26% | 152 |

With the primary Earth-corrected assumptions, 1,070 of 1,388 towns meet their needs from their own freight hinterlands and 218 with imports. Among the 329 proposed towns outside named claims, those counts are 296 and 31, with two shortfalls. At 10% marketed, 35 of those outside towns are short. The primary sliding-density scenario delivers 14.55 million full-ration equivalents for 18.66 million town residents. Its 20 largest towns account for 22% of demand and 49% of the shortfall. These are annual wheat and barley rations under specified labor and freight assumptions. Storage, other foods, interannual harvest risk, and autonomous political organization require separate models.

## Reproduce the staging atlas

Use the paired Release 3 market and settlement stage as `$stage`, a fresh working folder as `$work`, and an unused destination as `$out`.

```sh
python -I scripts/stage_generated_river_grain.py --stage "$stage" --work "$work" --mode raw
python -I scripts/stage_generated_river_grain.py --stage "$stage" --work "$work" --mode corrected
python -I scripts/stage_generated_river_grain.py --stage "$stage" --work "$work" --out "$out"
node scripts/check_generated_river_stage.cjs "$out"
python -I scripts/plot_generated_river_grain.py "$out" "$out/output/generated_river_grain_20261203/grain_supply_maps.png"
cp "$out/grain_supply_receipt.json" "$out/output/generated_river_grain_20261203/"
```

In the atlas, choose **Political reach → Town cereal supply**. The supply ledger uses annual person-year ration equivalents for the energy account. The downloadable CSV reports energy in annual kilocalories. Supply-supported governance and administration still need the paired grain outputs.

[Raw and Earth-corrected maps](../output/generated_river_grain_20261203/grain_supply_maps.png) · [Build receipt](../output/generated_river_grain_20261203/grain_supply_receipt.json)
