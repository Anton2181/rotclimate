# Standing winter forage, snow access and cut hay

The earlier fodder view counts new growth and cut surplus put into a feed store. This comparison lets unused growth stay in the field and tests whether it can bridge winter. It uses the same local annual usable dry matter and the same twelve growth bins as the staged pasture model. The fixed monthly intake adds up to half of each cell's annual production, the earlier Seasonal feed reference demand. The same pasture supports every variant.

Ordinary snow-limited grazing meets the year-round test intake at **166 of 167** matched northern sites in the corrected climate. Closing the snowiest month wherever it meets the snow threshold lowers the count to **59 of 167**. The equivalent change among the matched sites outside the former steppe area is **167 to 117**. Splitting surplus evenly between hay and standing forage restores full intake at every matched site in the closure test. The median northern site then uses hay for **8.3%** of annual demand, equivalent to one month's intake.

| Scenario | Corrected climate north / elsewhere, sites fully fed out of 167 | Original climate north / elsewhere, sites fully fed out of 163 |
| --- | ---: | ---: |
| Standing forage, open access | 167 / 167 | 163 / 163 |
| Standing forage, snow limited | 166 / 167 | 162 / 162 |
| Half cut, ordinary snow | 167 / 167 | 163 / 163 |
| All surplus cut | 167 / 167 | 163 / 163 |
| Standing forage, one snow month closed | 59 / 117 | 133 / 127 |
| Half cut, one snow month closed | 167 / 167 | 163 / 163 |

The original climate has a much smaller closure effect and a slightly higher count of full-feed northern sites than among their matches. The corrected result supplies a plausible reason for more backup hay or seasonal grazing flexibility. Turning it into a constraint on herding or settlement would require an estimate of actual closure frequency, forage quality, management and neighboring pasture.

## The feed and snow accounts

Fresh growth meets the current month's demand first. Each scenario cuts none, half or all of the surplus for hay. The remaining surplus enters a standing reserve. In later months, animals consume accessible standing forage before taking hay from the store. Snow-covered standing forage remains in the field and can become accessible later. Standing stock loses mass at a constant rate equivalent to 27% after four months. Hay loses 10% if held a full year and the store can hold 90 days of mean annual growth. Both stocks must repeat across years. All consumption, weathering, spoilage, storage overflow and unmet demand remain in the ledger. [Earlier forage storage comparison](YEAR_ROUND_FODDER_20261203.md)

The snow scenarios use the inherited temperature and precipitation recurrence to compute end-of-bin snow-water equivalent. The usable share of standing stock in a month is `1 / (1 + snow_mm / 25)`. The 25 mm scale is a sensitivity assumption. Snow-water equivalent describes the meltwater in the snowpack, and cannot indicate forage height, the hardness of a crust or a species' ability to push through it. The open-access scenario uses the same weathering with full access. A separate closure test makes standing forage completely inaccessible for the first snowiest modeled bin in cells that reach at least 25 mm. It tests a possible severe event without estimating when or how often one occurs.

The matched northern disadvantage in the corrected climate depends on that closure cutoff. At 50 mm, **127 of 167** northern sites and **125 of 167** matches elsewhere meet the year-round test demand on standing forage. The Earth field comparison and cutoff sweep are available in the [snow closure check](EARTH_SNOW_CLOSURE_CHECK_20261203.md).

## Earth evidence and limits

Mississippi State's tall-fescue summary describes around 25–30% loss of dry matter over winter. The 27% four-month scenario lies in that reported range. The atlas uses it as one plausible weathering rate, without transferring a tall-fescue estimate to other plants or climates as a fitted law. Saskatchewan field experiments found that stockpiled forage could support winter grazing, while snow and freezing rain reduced access compared with feeding baled hay. The studies motivate retaining a standing reserve and testing an access closure separately from its decay. [Mississippi State field guidance](https://extension.msstate.edu/publications/extending-the-grazing-season-stockpiled-tall-fescue) · [Saskatchewan experiments](https://harvest.usask.ca/items/53ebacd7-abc1-4d91-9b7e-b4eff1ff360d)

The calculation inherits an Earth-tested *growth timing* curve. Annual usable yield, the choice of herd demand, the snow-to-access conversion and allocation of surplus all remain scenarios. It excludes species-specific feeding behavior, protein and energy quality, the extra demands of cold weather, haymaking labor and access to other grazing grounds or trade. Every cell repeats an identical weather year, and a shortfall month measures missed dry-matter intake. It has no direct interpretation in mortality or political organization. [Pasture timing benchmark](FORAGE_SEASON_20261121.md)

## Reproduction

```sh
python scripts/stage_standing_winter_forage.py --stage /path/to/fodder-stage --out /path/to/winter-stage
python scripts/plot_standing_winter_forage.py --stage /path/to/winter-stage --out output/standing_winter_forage_20261203
node scripts/check_generated_river_stage.cjs /path/to/winter-stage
```

With **Experimental & diagnostics** enabled, open **Livelihoods → Standing winter forage and hay**. Each variant shows how many months fall short of the fixed intake. The cell-level CSV provides the proportions of the intake served by standing forage and hay, the total fed and the shortfall count. Both climates display the same generated river geometry.

The all-hay case agrees with the earlier 90-day mean-growth store wherever the previous intake limit is more than 0.000001 away from the test demand share. This check covers 245,031 original-climate cells and 245,030 corrected-climate cells. The feed ledger separately closes both the standing and hay stock cycles.
