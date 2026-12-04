# e198 subpolar storm track (4 Dec 2026): passes dev6, neutral on sealed DDD -> NOT adopted under sealed5

Diagnosis: Iceland / Greenland rain is 0.14-0.37 of observed (the four worst high-latitude rain ratios of the 142
regions). NCEP LTM column water there is only 30-40 % above the model's, so the gap is ascent: the model's storm band
sits at 45-50 N in winter and peaks over Iceland in summer, while the real Atlantic track runs north-east into the
Icelandic Low, strongest in winter. e198 (subpolar_storm) adds storm strength over the e183 basin geometry
(pole-open subpolar sea, entrance fade), spread subpolar_storm_km onto the coasts; subpolar_west keeps it to the
Irminger side (British Isles / W Europe untouched).

| candidate | S142 | dev6 q95 | finalist | Iceland T / Ploss | SW Greenl T | SE Greenl T / Ploss |
|---|---|---|---|---|---|---|
| r71 | 1 | - | - | 4.95 / 1.028 | 3.53 | 2.09 / 1.265 |
| st12 | 0.9931 | 0.9998 PASS | 0.9943 | 4.43 / 0.545 | 3.25 | 2.32 / 1.147 |
| st18 | 0.9907 | 0.9997 PASS | 0.9920 | 4.35 / 0.376 | 3.16 | 2.39 / 1.093 |
| st12h (+ heat 35) | 0.9927 | 1.0001 FAIL | - | 4.11 / 0.530 | 3.23 | - |

st18: fine28 0.99997 PASS, sentinel 1.000 PASS. Sealed DDD (fourth bank, H2,H3 x12, declared 7ee74a19d, drawn
da1e86357): every box exactly 1.0000 (none lies on the Irminger coasts; E Greenland boxes 74n38w / 70n36w are outside
the west-side footprint). sealed5 needs q05 < 1, so it FAILS: no harm out of sample, but no out-of-sample evidence
of gain either. DDD is spent. r71 stands; e198 stays in the code, default off.

The same structural question as the W45 Iceland heat (HANDOFF 4 Dec): a mechanism whose footprint is one basin can
pass dev6 now (three regions improved) but a random high-latitude sealed draw almost never lands in it. Owner
decision needed: allow a sealed draw restricted to the mechanism's footprint (e.g. bank boxes within 1,000 km of the
Irminger / Iceland seas), or keep the random draw.
