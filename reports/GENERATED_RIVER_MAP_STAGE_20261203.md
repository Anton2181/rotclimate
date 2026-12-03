# Combined Earth-fit map staging build

The staging atlas combines regional heartland density, regional language richness, foraging density variability, Forager lifeways and peak forage growth under one catalog. It uses the published r71 climate packets and the verified generated-river Harvest, population and foraging outputs for each climate. Both climate views use all 16,160 published river segments.

![Raw and Earth-corrected maps with shared legends for the five layers](../output/generated_river_map_stage_20261203/combined_map_layers.png)

The population CSV covers 9,083 land-containing blocks in each climate. Language richness displays the same Earth-corrected regional fit in both views, with 79 of 141 land regions meeting its coverage criteria. The other four maps load the selected climate's files. The Forager lifeways map includes the archived Earth evidence table. A link from the staged atlas opens the separate Earth calibration page for city footprints.

The staging builder checks climate and model hashes before combining the catalog. It rerenders the language and pasture layers from the verified packets. The older language views read the selected climate's array descriptors and evaluate the fit only over eligible farmland. The browser check exercises all five maps, climate switches, the generated river overlay, the population and language CSV downloads and the city-footprint evidence link at mobile and desktop widths.

Political reach, trade, administrative access and downstream settlement inventories still need the production rebuild. The staging catalog shows the matched layers available for this review. Its map and data hashes are in the [stage receipt](../output/generated_river_map_stage_20261203/stage_receipt.json).

## Reproduce the staging atlas

Use the published r71 Earth-fit atlas folder from commit `a268de533abbad8bf57775a0f61cca4305a26335`, the generated-river staging packets from the [river source migration](GENERATED_RIVER_CONSUMERS_20261202.md), and the Earth settlement-calibration folder from the [city footprint study](https://github.com/Anton2181/rotclimate/pull/2). The packet folder must contain `raw/data` and `corrected/data` with their own climate binaries, Harvest receipts, population and foraging files. The staging build writes to a fresh folder.

```sh
python -I scripts/stage_generated_river_maps.py \
  --published /path/to/atlases/earth_fit \
  --packets /path/to/generated-river-packets \
  --footprints /path/to/settlement_calibration \
  --out /path/to/new/stage
node scripts/check_generated_river_stage.cjs /path/to/new/stage
python -I scripts/plot_generated_river_stage.py /path/to/new/stage /path/to/combined_map_layers.png
```

The atlas route under the staging root is `/atlases/earth_fit/`.
