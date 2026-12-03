# Year-round fodder from seasonal growth and finite stores

Winter feed timing is a stronger constraint in the former steppe area than annual forage production. In the corrected climate, matched northern town sites have a median of **29.7 tonnes of annual usable dry matter per km²**, compared with **27.8 tonnes** at their matches elsewhere. The median northern site can sustain **zero** constant intake on fresh growth alone, versus **7.5%** of annual forage elsewhere. With a store sized to 90 days of mean growth, the median northern site can use **88%** year-round, versus **93%** elsewhere. More annual production makes their absolute dry-matter feed equivalents similar with that store.

The charts compare local resource cells at the same matched town coordinates used by the earlier travel analysis. The former steppe area is narrower than the whole northern interior. Towns are comparison locations, so the results do not give each town exclusive access to the pasture in its cell or estimate its actual herd.

In the corrected climate, zero fresh-growth intake occurs at 111 of 167 matched northern sites and 49 of 167 sites elsewhere. In the original climate the counts are 32 of 163 and 34 of 163. The stronger winter interruption depends on the corrected climate. Across both climates the two groups have similar median absolute feed equivalents in the 90-day storage scenario.

| Climate and storage scenario | Median share of annual forage, north / matched elsewhere | Median annual feed equivalents per km², north / matched elsewhere |
| --- | ---: | ---: |
| Corrected, fresh growth only | 0.0% / 7.5% | 0.00 / 0.95 |
| Corrected, 90-day mean-growth store | 88.1% / 93.0% | 11.41 / 11.33 |
| Corrected, 180-day mean-growth store | 98.5% / 98.7% | 12.83 / 12.07 |
| Original, fresh growth only | 5.5% / 12.1% | 0.74 / 1.43 |
| Original, 90-day mean-growth store | 91.0% / 95.4% | 11.50 / 11.37 |
| Original, 180-day mean-growth store | 98.6% / 98.7% | 12.59 / 11.94 |

An equivalent divides the constant annual dry matter the scenario can supply by 6.25 kg per day for 365 days. FAO's 250 kg reference animal gives a common unit. Livestock with other sizes, seasonal needs or productive requirements would require another intake. The calculation measures feed mass. It does not evaluate dietary quality, feed labor, herd demography, water adequacy, or political organization. [FAO feed requirements](https://www.fao.org/4/t0828e/T0828E09.htm)

## Model and Earth evidence

Use the stage's annual pasture grid. This carries the existing biomass, edibility, utilization, and cropped-area assumptions. Annual dry matter remains an input scenario. The application reconstructs its twelve growth bins from the matched climate. It checks the resulting lean-bin fraction against the published pasture data. The adopted timing proxy improved median monthly shape correlation from **0.837 to 0.890** across 425 held-out FLUXCOM-X blocks. That benchmark concerns plant growth timing, with no validation of annual usable forage, harvest or nutritional quality. [Forage timing benchmark](FORAGE_SEASON_20261121.md) · [Existing pasture resources](PASTURE_RESOURCES_20261104.md)

Fresh growth can cover demand in its own bin. Surplus can fill a finite store, with overflow removed and loss applied before the next bin. Store sizes are fixed fractions of local annual production, 90/365 and 180/365, expressed as days of mean growth. These stores can feed a smaller constant intake for longer. The maximum intake is found from every cyclic stretch of months with a full store at its start and from the discounted repeating-year limit. The store has to replenish itself. There is no initial feed gift. The monthly calculation assumes the usable surplus can be cut and stored, with no penalty for harvest labor, drying weather, or inedible residuals beyond the input allocation.

Assume that feed held a full year loses 10% of dry matter. This is about 6% after seven months under constant proportional loss. A modern alfalfa experiment reported 1.3% after seven months for covered bales on pallets and 5.8% for uncovered bales on the ground. That anchors the size of the scenario and illustrates how strongly management matters. It does not estimate preindustrial hay losses in the atlas. [Huhnke, hay storage experiment](https://elibrary.asabe.org/abstract.asp?AID=25995&CID=aeaj1993&JID=3&T=1&i=4&v=9)

Standing winter forage, crop residues, herd movement, and exchange could all supplement local new growth and cut fodder. A Saskatchewan experiment found lower use of stockpiled pasture under snow, freezing rain and wind compared with feeding baled hay. That leaves winter access to standing forage as an independent quantity to calibrate. An identical climate year repeats here. Bad harvest years and intervals when animals cannot reach water or forage would need additional tests. [Saskatchewan winter forage experiments](https://harvest.usask.ca/items/53ebacd7-abc1-4d91-9b7e-b4eff1ff360d)

## Reproduction

```sh
python scripts/stage_year_round_fodder.py --stage /path/to/earth-coverage-stage --out /path/to/fodder-stage
python scripts/plot_year_round_fodder.py --stage /path/to/fodder-stage --out output/year_round_fodder_20261203
node scripts/check_generated_river_stage.cjs /path/to/fodder-stage
```

With **Experimental & diagnostics** enabled, open **Livelihoods → Year-round fodder capacity**. The generated rivers and the former steppe reporting outline are shown in all scenarios. The CSV gives annual dry matter, the fraction usable year-round and feed equivalents for every pasture land cell. Gray represents an undefined fraction.

The intake solver was checked against an independent linear program and the existing repeating food-inventory solver. For each atlas climate and scenario, 113 sampled positive-supply cells can maintain the computed intake and run short when the fixed intake is increased.
