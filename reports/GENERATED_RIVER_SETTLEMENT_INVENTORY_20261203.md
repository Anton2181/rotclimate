# Town placement across the generated-river atlas

The normal settlement, trade-preparation and administrative world builders now allow proposed towns on eligible land throughout the atlas. Placement uses modeled countryside density, terrain, water and coast access, marked roads and the existing dry-land water rule. The staged Release 3 inventory applies the reviewed 800 km heartland prior and matches the number of proposals from the all-land base run. It preserves all 151 marked settlements in each climate. A proposed town outside named state claims has no assigned polity.

![Proposed towns inside and outside named state claims, with generated rivers and an annual local cereal test](../output/generated_river_settlement_inventory_20261203/settlements_and_claims.png)

| Climate | Proposed towns | Proposed outside named claims | Outside proposals meeting annual local cereal demand |
| --- | ---: | ---: | ---: |
| Raw | 1,196 | 318 | 73 |
| Earth-corrected | 1,237 | 329 | 62 |

The current geography supports towns outside the named states. Among Earth-corrected proposals, median input density is 24.6 people/km² outside claims and 21.8 inside. Median distance to generated freshwater is 1.6 km outside and 6.6 km inside. Median rain divided by potential evaporation is 0.81 outside and 0.45 inside. These comparisons describe the selected sites. The annual local cereal test includes modeled crop output and rural demand within the one-day inbound collection partition. Its totals use the sliding-density scenario. The rebuilt ledger also records which origins can use the same path in both directions in all twelve climatological months.

![Release 3 town residents, tracks and local cereal support in the sliding and flat density scenarios](../output/generated_river_settlement_inventory_20261203/settlement_resident_maps.png)

The Earth-corrected sliding-density scenario places 18.66 million modeled residents in towns, or 35.1% of the total. The flat-density scenario places 7.56 million in towns, or 14.2%. Both conserve the original rural-plus-town population. The sliding-density share exceeds the 20–30% range discussed in the earlier Roman settlement study. The Earth tests concern the location rule and the built-up area distribution, so this wider placement needs a fresh review of aggregate urbanization and food supply. The stage shows both population scenarios with their grain support and leaves affiliation as a separate field.

The normal routing preparation was verified against the new inventory in both climates, including the same minor tracks and 2,352 native downstream boat links. The existing staged trade maps and political reach still use the earlier town roster. Supply-supported reach, administration, coverage and mobility need rebuilt outputs before release. Market-population accounting retains its existing claimed-land scope.

## Reproduce the staging build

Use the paired [reach, trade and cereal stage](GENERATED_RIVER_REACH_STAGE_20261203.md) and its base reach caches. The builder checks their fingerprints, the reviewed Roman size model, the Release 3 placement evidence and the marked-place roster before deriving new positions, transport inputs and crop ledgers.

```sh
python -I scripts/stage_generated_river_settlements.py \
  --stage /path/to/paired/reach/site --base-cache /path/to/work/output/polity_map \
  --out /path/to/new/site
node scripts/check_generated_river_stage.cjs /path/to/new/site
python -I scripts/plot_generated_river_settlements.py /path/to/new/site residents.png --claims claims.png
```

In the staged atlas, choose **Political reach → Release 3 town inventory** to switch between density scenarios and download the selected climate's town CSV. The [build receipt](../output/generated_river_settlement_inventory_20261203/settlement_inventory_receipt.json) records the data identities, placement counts and conserved population ledgers.
