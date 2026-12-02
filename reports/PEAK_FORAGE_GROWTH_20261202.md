# Peak forage growth

The r71 atlas shows which season contains the strongest modeled forage
growth bin under **Livelihoods → Peak forage growth**. Each season is
three of the twelve growth bins from the local winter solstice. Ties
within a season keep that season's label. Ties across seasons get their
own label, as do cells with zero usable forage or unresolved timing.
The map uses the selected climate, and the place card and CSV report
the same category.

![Raw and Earth-corrected maps of peak forage growth](figures/peak_forage_growth_20261202.png)

The adopted timing curve was tested against FLUXCOM-X monthly plant
productivity on 425 held-out Earth blocks. Median correlation of the
normalized monthly shapes rose from 0.837 to 0.890. Peak timing within
one month rose from 61% to 67% of blocks. Those tests concern timing at
the benchmark scale. Annual usable dry matter follows the pasture
resource scenario.

| Peak season | Raw climate cells | Earth-corrected climate cells |
|---|---:|---:|
| Winter | 1,846 | 2,146 |
| Spring | 68,273 | 64,317 |
| Summer | 130,982 | 132,583 |
| Autumn | 43,890 | 45,939 |
| Tied across seasons | 40 | 46 |

The Earth correction changes the category of 15,183 out of 245,031
analysis cells containing land, or 6.2%. These are cell counts. The
seasonal pasture and mobility calculations use the full monthly
growth curve. The new view shows its peak only.

The r71 export checks each climate and Harvest fingerprint against the
published pasture packet, then reproduces the stored lean-month
fractions from the normalized growth curve. It appends the `peak_season`
field to the binary and NPZ grids. Codes 1–4 are winter through autumn.
Codes 0, 5, and 6 are zero usable forage, a tie across seasons, and
unresolved timing. Code 255 is water. The regular pasture builder
includes the map on future atlas builds.

- [Atlas view protocol](../calibration/forage_season_20261121/atlas_peak_growth.json)
- [FLUXCOM-X timing benchmark](FORAGE_SEASON_20261121.md)
- [Pasture resource and storage assumptions](PASTURE_RESOURCES_20261104.md)
