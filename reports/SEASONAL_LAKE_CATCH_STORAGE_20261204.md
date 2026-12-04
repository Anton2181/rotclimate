# Seasonal lake catch and storage

The Finnish commercial catch calendar puts the minimum storage needed for an even fish ration at **14.4% of annual catch**. In the corrected atlas climate, disallowing catch in months with freezing air raises that minimum to **23.9%** around the former steppe area and **14.8%** elsewhere. The original climate gives **20.8%** and **14.4%**. These percentages add the minimum stocks at each receiving cell and divide by the catch allocated to those cells. They do not model an area-wide store or sharing between cells.

| Climate | Former steppe area using Finnish timing | Former steppe area with freezing-air restriction | Elsewhere with freezing-air restriction |
|---|---:|---:|---:|
| Corrected | 14.4% | 23.9% | 14.8% |
| Original | 14.4% | 20.8% | 14.4% |

The scenario gives one way to account for the seasonal work of provisioning a lake settlement. Both scenarios use the same annual catch. The modeled change is when the catch becomes available and how much has to be carried across months.

## What the Earth calendar captures

Finland's monthly commercial inland catch records cover ten complete years from 2016 through 2025. Normalize the monthly wet-weight catch within each year and average the five profiles from 2016–2020. In each of the five later years, that template is closer to the observed calendar than a uniform one. The mean share of annual catch that would have to move between months is **7.5%** with the template and **17.6%** with uniform timing. The score is half the sum of absolute differences over the twelve months. October accounts for **15.9%** of the fitted calendar and **18.6%** across the five later years. [Finnish monthly catch table](https://statdb.luke.fi/PxWeb/pxweb/en/LUKE/LUKE__kal__kausis/0800_kausis.px/) · [Methods and reporting](https://www.luke.fi/en/statistics/commercial-inland-fishery/description-of-commercial-inland-fishery-statistics)

The commercial mix conceals differences by species. In the five later years, December through February account for **71.4%** of the burbot catch and **14.9%** of all fish. Lake Pääjärvi field sampling also found seasonal differences by species and habitat, with several species still abundant in winter catches. The Finland calendar measures catches with modern effort, gear and regulation. It serves as a timing reference. The winter-closure case tests the consequences of a different way of fishing. [Lake Pääjärvi field study](https://doi.org/10.1111/jfb.15865)

## The atlas calculation

Use the catch allocation and Finland-derived 7.4 kg per hectare of water per year from the earlier lake budget. Apply the observed monthly shares to its fixed annual mass. January through December are aligned to the twelve atlas climate bins beginning at the winter solstice. In the sensitivity, a source lake pixel has zero catch in a bin if its interpolated, lapse-adjusted mean air temperature is at or below 0°C. Spread the pixel's own annual budget across the remaining bins in proportion to the Finnish template. Allocate each month's catch to land using the same 25 km source-by-source rule. The cell-level annual catch agrees with the previous stage in both climates. [Annual lake catch budget](LAKE_HARVEST_NEAR_SHORES_20261204.md)

Each land cell consumes an equal ration in each monthly bin. The maximum cumulative catch deficit across any consecutive run of bins is the minimum storage for a repeating year with perfect preservation. Each reported capacity is verified in the repeating inventory ledger. Storage is expressed in whole-fish wet-weight equivalent. Drying, freezing or smoking would change weight, edible yield and storage losses. The air-temperature cutoff is a sensitivity assumption. It gives no observation of lake ice, winter access, species choice or changes in annual fish production.

## Reproduction

```sh
curl -fsS -H 'Content-Type: application/json' --data @output/seasonal_lake_catch_20261204/luke-0800-query.json \
  https://statdb.luke.fi/PxWeb/api/v1/en/LUKE/kal/kausis/0800_kausis.px -o /tmp/luke-monthly-catch.json
python scripts/stage_seasonal_lake_catch.py --stage /path/to/annual-lake-stage --source /tmp/luke-monthly-catch.json --out /path/to/catch-season-stage
python scripts/plot_seasonal_lake_catch.py --stage /path/to/catch-season-stage --out output/seasonal_lake_catch_20261204/seasonal_lake_catch.png
node scripts/check_generated_river_stage.cjs /path/to/catch-season-stage
```

The receipt records the pinned Luke response and the 120 monthly observations for each of the three reported catch series. With **Experimental & diagnostics** enabled, open **Foraging → Seasonal lake catch and storage**. Both climate variants use the generated rivers. The download gives the annual catch, both minimum stocks and twelve months of redistributed catch for each land cell.
