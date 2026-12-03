# Year-round reach across travel budgets

The earlier footpath experiments measured catchments at two and four days each way. This stage uses the same fixed town roster, uniform walking pace factor, population, slopes, weather, coast, ports and generated river network. It compares all budgets from one to six days each way in half-day steps and maps the minimum budget needed to reach one, three or five other towns.

The corrected climate's large northern catchments are comparable to their matches through three days each way. At **3½ days**, the 90th percentile reaches **97,335** people in the former steppe area and **142,225** elsewhere. At six days the comparison is **290,486 versus 450,066**. In the original climate a gap appears by three days and widens at 3½. This is a shift in the upper end of a travel-time curve.

| Days each way | Corrected climate 90th percentile north / elsewhere | Original climate 90th percentile north / elsewhere |
| --- | ---: | ---: |
| 2 | 35,427 / 34,039 | 40,116 / 40,013 |
| 3 | 72,013 / 66,048 | 81,573 / 91,024 |
| 3½ | 97,335 / 142,225 | 114,038 / 161,226 |
| 4 | 130,696 / 193,066 | 153,184 / 228,085 |
| 6 | 290,486 / 450,066 | 338,818 / 465,896 |

At four days, **14 of 167** northern towns in the corrected climate can reach three peers, versus **46 of 167** comparison towns. At six days the counts are **95 versus 122**. Yet **159** northern towns reach at least one peer versus **145** comparison towns in that six-day window. The original climate also has similar access to a first peer and fewer northern towns with five peers at six days. It reverses the three-peer comparison at six days, with **133 of 163** northern towns and **120 of 163** comparison towns reaching that many. Peer counts and the size of the largest population catchments capture different aspects of access.

The half-day samples locate where the curves diverge in this experiment. They give no evidence for a universal transition at 3½ days, which should not be used as an administrative threshold. The main calibration candidate is the joint pattern of reachable population and peer towns as the travel budget extends from local to regional trips.

## How to read the measures

For each town and destination, compute the shortest outbound and return leg independently each month. The travel budget for that pair is the longest of the 24 legs. Routes can change with the weather. The same two endpoints must qualify in all months. For a town with several neighbors, the trip to each neighbor starts again from the original town.

The year-round population catchment at any budget is the sum of modeled residents at qualifying land cells. Resident counts can overlap between catchments. The time to a given number of neighboring towns is the corresponding ordered trip time, excluding the origin. A blank CSV estimate or gray map dot indicates the requested number of neighbors lies beyond the tested six days each way or cannot be reached year-round. “Three neighbors” is an adjustable map comparison, with no assigned institutional meaning.

The matched groups are the same generated town sites from the earlier comparison. In the corrected climate they include 167 pairs. In the original climate they include 163. The former steppe target is only the reporting area, and covers part of the full northern interior. The calculation uses no painted claims or drawn roads. It does use sea routes and generated river travel, including monthly weather and ford costs inherited from the earlier atlas.

## What Earth can calibrate

Historical evidence should set the trip budget by purpose and geography. In his study of rural China, Skinner described standard marketing areas whose extent varied substantially. Easy walkable access was common, and some peripheral trips exceeded a day each way. Those observations concern actual market trips and schedules. They provide no universal number of connected towns or days of travel at which an administration forms. [Skinner, *Marketing and Social Structure in Rural China, Part I*](https://www.cambridge.org/core/journals/journal-of-asian-studies/article/abs/marketing-and-social-structure-in-rural-china-part-i/20071250B7BC9B70B1C47DF11B608FCA)

An Earth comparison would first check reconstructed travel times against observed journeys of the same kind. It would then test whether the population or number of peer towns within those budgets predicts distinct outcomes such as market frequency, the largest market tier or levels of government. The model's year-round access remains a transport constraint. The outcomes would require dated evidence on the activities and their frequencies. The Seshat comparison found insufficient road adoption dates to establish the political ordering. [Earth road chronology](EARTH_ROADS_AND_ADMINISTRATIVE_TIERS_20261203.md)

## Reproduction

```sh
python scripts/stage_year_round_town_link_time.py --stage /path/to/pace-stage --work /path/to/work --mode raw
python scripts/stage_year_round_town_link_time.py --stage /path/to/pace-stage --work /path/to/work --mode corrected
python scripts/stage_year_round_town_link_time.py --stage /path/to/pace-stage --work /path/to/work --out /path/to/link-stage
python scripts/plot_year_round_town_link_time.py --stage /path/to/link-stage --out output/year_round_town_link_time_20261203
node scripts/check_generated_river_stage.cjs /path/to/link-stage
```

With **Experimental & diagnostics** enabled, open **Administration → Time to reach neighboring towns**. The map shows trip times for one, three or five neighboring towns. Its CSV includes exact times where reachable and the count of people, other towns and available marketable cereal before shipping at every half-day budget.
