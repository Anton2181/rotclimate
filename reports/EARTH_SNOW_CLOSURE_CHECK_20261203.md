# Snow-water equivalent, ice layers and winter grazing closures

Under the corrected climate, a closure cutoff of 25 mm snow-water equivalent (SWE) yields a 58-site northern disadvantage among matched sites. At 50 mm, the counts are **127 of 167** northern sites fully fed and **125 of 167** matched sites elsewhere. This sensitivity applies to a hypothetical closure at the first snowiest month, with unchanged ordinary snow access and the same demand, growth and hay assumptions.

## Check against snow pits

The Finnish Meteorological Institute's four Sodankylä sites have 32 profiles collected from March to May 2023. The check counts a profile as containing ice if the field workbook records the class `ifil` or `fi` in any layer. Bulk SWE estimates use total measured layer thickness multiplied by the tube's bulk density, with one missing density omitted. This accounts for depth. The workbook's cached SWE formulas generally divide density by 20 regardless of the measured depth. [Field workbooks](https://doi.org/10.57707/fmi-b2share.49feab821c4049a9a9c43a61468668a5) · [Study methods](https://doi.org/10.5194/egusphere-2025-5771)

Of the 31 profiles with enough data to estimate SWE, **21** have a recorded ice layer and **10** have none. All 31 exceed 25 mm. Profiles with a recorded layer span **118–191 mm**, and those with no recorded layer span **80–185 mm**. The overlapping ranges illustrate why SWE alone cannot diagnose an ice layer. The profiles describe one spring in one area. They do not sample conditions around 25 mm or measure animal access, and they cannot establish closure frequency. [Arctic snowpit and satellite comparison](https://doi.org/10.5194/tc-17-889-2023) · [Mongolian snowmelt and icing study](https://doi.org/10.3390/rs11202392)

## Atlas sensitivity

| Minimum SWE to test a closure | Corrected north | Corrected elsewhere | Original north | Original elsewhere |
| ---: | ---: | ---: | ---: | ---: |
| Ordinary access | 166 | 167 | 162 | 162 |
| 25 mm | 59 | 117 | 133 | 127 |
| 50 mm | 127 | 125 | 145 | 136 |
| 75 mm | 145 | 138 | 156 | 148 |
| 100 mm | 163 | 158 | 161 | 156 |
| 125 mm | 165 | 161 | 162 | 158 |

Counts give sites meeting the fixed dry-matter intake every month on standing forage. There are 167 pairs in the corrected climate and 163 in the original climate. The eligibility cutoff determines which sites receive a closure. Its increase leaves the selected month unchanged at a site still eligible and restores the ordinary scenario at a site no longer eligible. The corrected northern count exposed to closure drops from 108 at 25 mm to 40 at 50 mm. Among the matches outside the north it falls from 50 to 42. The half-cut hay case meets test demand at every matched site across all tested cutoffs in both climates. [Standing winter forage scenarios](STANDING_WINTER_FORAGE_20261203.md)

The tested thresholds define stress scenarios. Using them to infer a geographic difference in recurring grazing closures would require information about submonthly melt, precipitation phase and refreezing, plus observed ice persistence and livestock access. The current atlas repeats one monthly climate year.

## Reproduction

```sh
python scripts/earth_snow_closure_check.py --source /path/to/fmi-workbooks --stage /path/to/winter-stage --out output/snow_closure_check_20261203
```

The script verifies the four pinned workbooks, checks the staged snow-month counts at all land cells in both climates and reproduces the 25 mm matched result before evaluating the alternate cutoffs. The JSON preserves the observations, eligibility counts, intake counts and source fingerprints. The comparison uses the earlier matched rosters and standing-forage exports.
