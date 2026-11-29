# e169 perennial land ice: screen 1 (29 Nov 2026) - NEGATIVE, parked

12 polar boxes (retired_d), r66 vs s1 (seasonal_spinup_years 1 only), v1 (albedo 10, dark 10, cap 0.8, c 2),
v2 (20, 20, 1.0, 2). T monthly MAE / annual bias (C):

| box | r66 | s1 | v1 | v2 |
|---|---|---|---|---|
| bk_67s_94e (E Antarctic slope 1.4-1.9 km) | 25.7/+25.7 | 26.1 | 22.8 | 19.1 |
| bk_68s_84e | 18.7/+18.7 | 19.2 | 16.1 | 12.9 |
| bk_69s_115e (2.1-2.3 km) | 6.0/+5.8 | 6.1 | 6.5/-2.1 | 11.2/-10.0 |
| bk_63n_47w (SW Greenland ice 2.1-2.5 km) | 2.8/-1.6 | 2.8 | 9.1/-9.1 | 16.6/-16.6 |
| bk_67n_35w (E Greenland) | 3.1/+3.0 | 3.1 | 3.0/-1.7 | 7.6/-6.8 |
| tundra/Lapland/Iceland boxes | unchanged (not flagged as ice, as intended) |

- The extra spin-up year alone changes nothing (<= 0.5 C).
- The rule over-cools the ice boxes that were already near right (Greenland, 115 E) and only partly fixes the two
  worst boxes, whose model warmest month is near 0 C so they are only half flagged. The warm bias there is
  year-round and starts in the zonal land column (+15 C at 67 S midsummer; winter -24 vs obs_sl -40).
- OBSERVATIONS SUSPECT: WorldClim gives bk_67s_94e (lower, nearer the coast) 12 C colder than bk_69s_115e
  (higher, further inland): annual -39 vs -27. Stations: Mirny (66.55 S 93.0 E, 40 m) annual about -11 (Jan -2,
  Jul -17.6); Pionerskaya (69.7 S 95.5 E, 2740 m) about -38. Linear in height gives about -27 at 1.6 km, so
  WorldClim looks about 12 C too cold and the model about 13 C too warm (half the scored error).
- NEXT: check WorldClim Antarctic boxes against READER station climatologies before fitting to them; a real
  ice-sheet fix belongs in the zonal land column (land ice in the latitude column), for r70.
