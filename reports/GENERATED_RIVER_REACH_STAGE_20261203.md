# Base political reach, trade and cereal work using generated rivers

The paired r71 builds use the corresponding generated-river Harvest, published climate and shared winds. They recalculate base town placement, travel, political reach and directed trade through the atlas's regular exporters. Boats follow the native generated channel connections. This stage uses the original base settlement rule and its Earth-tested transport assumptions. The supply-supported release-3 settlement model has its own town placements and ledgers.

![Raw and Earth-corrected political reach and directed trade](../output/generated_river_reach_stage_20261203/reach_trade_maps.png)

![Raw and Earth-corrected travel and seasonal reach](../output/generated_river_reach_stage_20261203/reach_travel_maps.png)

Each trade view uses its climate's recalculated freight network. The market CSV describes the modeled countryside population assigned to each market. The trade export checks that assigned and unassigned people sum to the eligible population and that routes carry positive finite weights. Route weights are relative modeled traffic. The 200 m³/s boat eligibility cutoff remains a discharge proxy with regional differences in [Earth route coverage](https://github.com/Anton2181/rotclimate/pull/10).

| Climate | Town nodes | Countryside people assigned to markets | Eligible people left unassigned |
| --- | ---: | ---: | ---: |
| Raw | 1,027 | 37.82 million | 244 |
| Earth-corrected | 1,059 | 38.78 million | 245 |

Chromium verified both climates at 390 px and 1280 px, including all three trade views, the market CSV, the restored cereal-work views and the five existing staging layers.

## Cereal-work grids

The same generated-river Harvest now supplies the listed field-work, cropped area, reaping staff and calendar maps in both climates. The crop response was checked against the encoded Harvest values before writing the maps. Barley is the least-work choice in every modeled cereal cell, just as in the published comparison. With 336 listed hours per hectare for wheat and 208 for barley, wheat would need 1.62 times barley's energy yield to tie. Its modeled yield reaches at most 94.25% of barley's where both produce, and every wheat-producing cell also produces barley. The maps describe that labor-cost scenario. Wheat and barley shares on Earth still need a separate check that accounts for crop choice.

![Raw and Earth-corrected cereal work, cropped area, staffing and harvest calendars](../output/generated_river_reach_stage_20261203/cereal_work_maps.png)

## Production dependencies

The published r71 settlement, supply-supported reach and administrative packets record older Harvest fingerprints for both climates. Coverage and presence/mobility also need matching packets. The existing release-3 builder checks reproduced town positions and archived collection catchments before building its ledgers. Rebuilding the active release-3 layers requires a consistent set of town positions, collection paths and market supply outputs before rerunning administrative access and supply-supported reach. The regenerated cereal-work grids now provide their corresponding crop labor inputs.

A placement preflight replayed the release-3 seed, heartland prior and archived seat-population parameter on the new Harvest inputs. It reproduced the marked anchors. The raw climate produced 913 proposed towns compared with 883 in the archived inventory, with 307 exact cell matches. The corrected climate produced 922 compared with 902, with 323 exact matches. These counts describe the migration with the archived spacing input fixed. The release-3 migration still needs its count-matching step and a fresh collection and provisioning ledger.

## Reproduce the staging build

Start with the paired climate/Harvest site built by [the combined stage](GENERATED_RIVER_MAP_STAGE_20261203.md). Both climate runs can use the same work folder. The normal directed-trade checkpoints are stored under that folder and can resume the same scenario after an interruption.

```sh
python -I scripts/stage_generated_river_reach.py --stage /path/to/combined --work /path/to/work --mode raw
python -I scripts/stage_generated_river_reach.py --stage /path/to/combined --work /path/to/work --mode corrected
cp -a /path/to/combined /path/to/work/cereal-site
python -I scripts/build_cereal_work_maps.py --atlases-root /path/to/work/cereal-site/atlases --out /path/to/work/cereal-review
python -I scripts/stage_generated_river_reach.py --stage /path/to/combined --work /path/to/work \
  --farm-site /path/to/work/cereal-site --out /path/to/new/site
node scripts/check_generated_river_stage.cjs /path/to/new/site
python -I scripts/plot_generated_river_reach.py /path/to/new/site /path/to/figures
```

The [verification receipt](../output/generated_river_reach_stage_20261203/reach_stage_receipt.json) carries the paired input hashes, generated-network identity, model output hashes and population reconciliation.
