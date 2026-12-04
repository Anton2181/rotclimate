# e183f probes (4 Dec 2026): can the Iceland heat pass dev6 by helping more regions?

dev6 resamples the 97 regions; a resample leaves out a given region 37 % of the time, so a fix needs >= 3 improved
regions and no worsened one to reach q95 < 1. s70 changes only Iceland (-1.46 C), SE Greenland bk_67n_35w (+0.04 C,
already 1.8 C too warm) and Patagonia (tiny), so q95 = 1.0001.

Monthly T MAE (C), r71 box probes, heat 70, entry 0.99, lat1 74:
| variant | Iceland 64n19w | SE Greenl 67n35w | SW Greenl 63n47w | British Isles | N Norway 69n20e | E Greenl 69n26w |
|---|---|---|---|---|---|---|
| r71 | 4.95 | 2.09 | 3.53 | 1.12 | 1.31 | 1.73 |
| s70 (west, path 693, lat0 60, offshore 1) | 3.50 | 2.13 | 3.53 | 1.12 | 1.31 | 1.73 |
| west, path 1500, lat0 60 | 2.69 | 2.35 | 3.53 | 1.12 | 1.31 | 1.73 |
| west, path 1500, lat0 56 | 3.30 | 2.77 | 3.10 | 1.12 | 1.31 | 1.73 |
| not west, path 1500, lat0 60 | 1.70 | 4.06 | 2.95 | 2.56 | 1.31 | 1.73 |
| e183f island 3e5 km2, offshore 200, west, path 1500, lat0 60 | 2.89 | 2.31 | 3.53 | 1.12 | 1.31 | 1.73 |
| e183f, offshore 200, not west, lat0 60 | 1.82 | 3.75 | 3.09 | 2.51 | 1.31 | 1.73 |
| e183f, offshore 300, not west, lat0 56 | 2.27 | 5.11 | 2.61 | 4.40 | 1.31 | 1.73 |

e183f (subpolar_island_km2: the cold coastal band is measured only from large land masses) does not protect SE Greenland:
its extra warmth arrives through the air from the heated open sea, not through the coastal water. SE Greenland's
existing +1.8 C warm bias (East Greenland Current, katabatic outflow from the ice sheet) is the missing cold piece; any
Irminger heat makes it worse. N Norway and E Greenland never respond. No variant improves >= 3 dev6 regions without a
worsening, so the Iceland fix stays blocked by dev6 unless the owner allows a localized-fix route (HANDOFF, 4 Dec).
e183f is default off (r71 reproduces bit for bit; test failures unchanged, 23 pre-existing in the config/param subset).

Stronger e26 cold east-coast current (subpolar_current 9.16 -> 14): SE Greenland 2.09 -> 2.04 only, British Isles
1.12 -> 1.76 (rain loss 0.35 -> 0.64), N Norway 1.31 -> 1.41; with the Iceland heat (west, path 1500) Iceland 2.77,
SE Greenland 2.25. Not a way through: SE Greenland's warm bias needs its own mechanism (ice-sheet katabatic outflow /
sea-ice-laden coastal current), not a stronger generic gyre current.
