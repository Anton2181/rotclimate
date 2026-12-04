# Seasonal town contacts

Many towns with few year-round connections have a wide choice of neighbors in a recurring seasonal window. At four travel days each way in the corrected climate, **14 of 167** matched northern towns can reach three peers year-round. In their best two consecutive months, **166 of 167** can. Among matches elsewhere, the corresponding counts are **46** and **165**. The better-connected towns elsewhere still reach more peers during their best window.

| Travel days each way | Corrected north, every month → best two months | Corrected elsewhere | Original north | Original elsewhere |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 0 → 11 | 1 → 22 | 0 → 10 | 3 → 22 |
| 3 | 0 → 144 | 6 → 136 | 1 → 135 | 8 → 131 |
| 3½ | 1 → 162 | 16 → 159 | 4 → 155 | 26 → 150 |
| 4 | 14 → 166 | 46 → 165 | 33 → 158 | 51 → 161 |
| 5 | 51 → 167 | 94 → 167 | 84 → 163 | 95 → 163 |
| 6 | 95 → 167 | 122 → 167 | 133 → 163 | 120 → 163 |

Counts give towns able to reach at least three peer towns. There are 167 matched pairs in the corrected climate and 163 in the original climate. Within the four-day budget, the 90th-percentile peer count in the best two months is **10 versus 14** in both climates. By six days, it is **23 versus 34** in the corrected climate. Seasonal contact can be common while the largest regional networks are still smaller.

## Travel window

The calculation keeps the exact generated town roster, uniform path pace, terrain, monthly weather, ports and generated river network from the year-round link comparison. For every month and pair, both directions must be within the budget. Each town evaluates all twelve adjacent pairs of months, including the window across the year seam. A destination is counted only if the same town qualifies in both months of the chosen window, and a town uses one shared window for all its destinations. Each peer represents a separate trip. The map uses the highest count over those windows for each town. The CSV gives the first maximizing month if there is a tie and leaves it blank when no peer qualifies. It also gives the year-round count and the difference for each travel budget. [Year-round link comparison](YEAR_ROUND_TOWN_LINK_TIME_20261203.md)

The model uses monthly snapshots in a repeating year. Trips may take different paths between months. It does not track conditions on particular departure days, overnight stops, actual traffic, or whether neighboring towns agree on a meeting. The model uses the former steppe outline only when reporting the two groups, and computes the same travel measure everywhere.

## Earth evidence

The Karkara fair in the Central Asian highlands was established as a two-month annual event in 1893. Historical research connects its timing and location to earlier pastoral movements and exchange. It gives a documented example of a recurring event lasting two months. It gives no general four-day travel threshold or relationship between three neighboring towns and institutions. Historical and ethnographic records from the Canadian Arctic also show networks connecting settlements and other significant places across seasons. Travelers can shift travel modes as surface and weather conditions change, including using sea ice. The atlas uses its inherited transport modes. [Karkara historical study](https://doi.org/10.1017/S1740022825100181) · [Inuit trail network study](https://doi.org/10.1007/s10745-009-9213-x) · [Seasonal trail access study](https://doi.org/10.1038/s41558-019-0435-7)

The useful distinction for this atlas is between communities that can meet seasonally and communities that can maintain regular contact all year. Seasonal reach can guide possible meetings and fairs. A stronger calibration would compare modeled catchments with recorded origins of participants and actual trip times. Assigning political organization would additionally require evidence linking those travel measures to the frequency and scale of governing activity.

## Reproduction

```sh
python scripts/stage_seasonal_town_contact.py --stage /path/to/winter-stage --work /path/to/work --mode raw
python scripts/stage_seasonal_town_contact.py --stage /path/to/winter-stage --work /path/to/work --mode corrected
python scripts/stage_seasonal_town_contact.py --stage /path/to/winter-stage --work /path/to/work --out /path/to/contact-stage
python scripts/plot_seasonal_town_contact.py --stage /path/to/contact-stage --out output/seasonal_town_contact_20261204
node scripts/check_generated_river_stage.cjs /path/to/contact-stage
```

With **Experimental & diagnostics** enabled, open **Administration → Seasonal town contacts**. The three views use the generated rivers. The build checks all six year-round peer counts at each of the 1,347 original-climate and 1,388 corrected-climate towns against the independent earlier routing sweep.
