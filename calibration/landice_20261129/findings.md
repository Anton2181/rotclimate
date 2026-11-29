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

## WorldClim 2.1 vs READER stations (BAS; long-term means of all available years; raw pages in data/cache/reader)
Annual mean C (WorldClim nearest valid 5' pixel - station):

| station | lat, lon, m | READER Jan / Jul / ann | WorldClim ann | WC - stn |
|---|---|---|---|---|
| Mirny | 66.5S 93.0E 30 | -1.8 / -16.7 / -11.2 | -32.6 | **-21.4** |
| Davis | 68.6S 78.0E 13 | 0.9 / -17.5 / -10.1 | -15.8 | -5.7 |
| Syowa | 69.0S 39.6E 21 | -0.7 / -17.5 / -10.4 | -14.3 | -3.9 |
| Molodeznaja | 67.7S 45.9E 40 | -1.0 / -17.4 / -10.9 | -12.5 | -1.6 |
| Novolazarevskaya | 70.8S 11.8E 119 | -0.4 / -17.1 / -10.2 | -11.8 | -1.6 |
| Mawson | 67.6S 62.9E 16 | 0.0 / -18.1 / -11.2 | -11.4 | -0.2 |
| Casey | 66.3S 110.5E 42 | -0.1 / -14.8 / -9.3 | -9.0 | +0.3 |
| Dumont d'Urville | 66.7S 140.0E 43 | -0.9 / -16.6 / -10.8 | -11.6 | -0.8 |
| Vostok | 78.5S 106.9E 3490 | -32.1 / -66.6 / -55.1 | -48.0 | **+7.1** |
| Concordia (Dome C) | 75.1S 123.2E 3233 | -31.5 / -63.5 / -52.9 | -36.5 | **+16.4** |

WorldClim's Antarctic field is wrong by up to 21 C, worst in the Mirny-Davis sector (80-100 E), which is exactly
where the two worst pool boxes sit (bk_67s_94e, bk_68s_84e), and 7-16 C too warm on the plateau. Scores on
Antarctic boxes measure WorldClim's interpolation as much as the model.
