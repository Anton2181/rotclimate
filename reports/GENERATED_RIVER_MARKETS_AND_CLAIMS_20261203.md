# Markets, claims and travel on the Release 3 town roster

Both climate versions of the staging atlas use the [Release 3 settlement inventory](GENERATED_RIVER_SETTLEMENT_INVENTORY_20261203.md) for political reach, the transport graph and directed trade. The recorded places remain in the roster. Proposed towns outside named claims remain unaffiliated and can receive freight. The freshwater network and directed boat channels come from the same generated river geometry used by the climate and cereal layers.

The market model assigns baseline modeled residents over all occupied land to the cheapest reachable market to bring goods into town. Market size here is the population assigned to a catchment before the town resident scenarios allocate people. The new **Markets and state claims** view compares the painted claim at each occupied origin with the claim at its market. The CSV lists each market's coordinates, the named claim at the market if one exists, and the number of people assigned from outside named claims. The population ledger includes disconnected places.

| Modeled market assignment | Raw climate | Earth-corrected climate |
| --- | ---: | ---: |
| Towns in the routing graph | 1,347 | 1,388 |
| Residents outside named claims | 14.21 million | 14.32 million |
| Residents outside claims assigned to markets outside claims | 12.97 million | 13.06 million |
| Residents outside claims assigned to markets in named claims | 1.22 million | 1.26 million |
| Residents in named claims assigned to markets outside claims | 1.68 million | 1.75 million |

The reach maps use the same positions and minor tracks. The general road-and-town accessibility maps include unaffiliated towns. The **De facto and de jure** view models named state holdings and can differ from painted claims. Market catchments and reach describe different properties of the landscape.

The transport model retains its Earth reference costs, direction-specific river travel, and seasonal sailing limits. The gravity weights represent relative traffic potential. The market scenario applies travel costs without political tolls or conflict and omits shipments between two markets outside the 300 largest. Earlier Roman tests found little predictive value for town size from modeled market access. The wider food, supply-supported governance, administration, coverage and mobility layers still need the new roster.

## Preliminary grain feasibility

A separate check applied the existing wider grain supply model to the fresh Release 3 positions, cereal potential, field-work hours and generated-river freight graph. It used the sliding-density town and rural ledgers, a 600-hour annual field budget per worker, a 30-day reaping window, the 270 road-km freight limit and the Roman-calibrated 39.2% marketed share. In the Earth-corrected scenario, 327 of 329 proposed towns outside named claims can meet their full modeled cereal ration, compared with 294 at the 10% marketed sensitivity. Across all settlements, the primary scenario supplies 77.9% of the requested town rations. Wider food access can support many small towns while the overall higher-density urban population still strains the production and transport budget. The governance maps still need a supply-fed rebuild. [Wider grain supply model](SETTLEMENT_WIDE_SUPPLY_20261113.md)

## Reproduce the staging atlas

Use the paired Release 3 town inventory stage as `$stage`, a fresh working folder as `$work`, and an unused destination as `$out`.

```sh
python -I scripts/stage_generated_river_reach.py --stage "$stage" --work "$work" --mode raw
python -I scripts/stage_generated_river_reach.py --stage "$stage" --work "$work" --mode corrected
python -I scripts/stage_generated_river_reach.py --stage "$stage" --work "$work" --out "$out"
node scripts/check_generated_river_stage.cjs "$out"
python -I scripts/plot_generated_river_reach.py "$out" "$out/output/generated_river_markets_20261203" --skip-cereal
cp "$out/reach_stage_receipt.json" "$out/output/generated_river_markets_20261203/"
```

In the atlas, choose **Political reach → Trade routes → Markets and state claims**. Switch climates to inspect the paired geography. The build verifies the input inventory, exact settlement positions, unassigned population, market table, the two climate and Harvest packets, and generated river provenance.

[Market claims map](../output/generated_river_markets_20261203/market_claims_map.png) · [Reach and trade maps](../output/generated_river_markets_20261203/reach_trade_maps.png) · [Travel and seasonal maps](../output/generated_river_markets_20261203/reach_travel_maps.png) · [Build receipt](../output/generated_river_markets_20261203/reach_stage_receipt.json)
