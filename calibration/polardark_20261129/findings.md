# e167 sea_ice_dark_s: polar-night freezing (2026-11-29, vs r65)
Screen 1 (screen1.txt, finalist1.txt): d30 obj 1.0936, d80 1.1296 (FAIL). Sentinel S 0.886 / 0.864:
Kolyma sn_69n_156e T MAE 11.6 -> 4.99 / 4.40 C, Antarctic sn_69s_46e 14.1 -> 10.3 / 9.8 C, Yukon sn_62n_136w 4.33 -> 3.7.
Harm: u2_52s_71w 1.78-1.88 (Drake Passage freezing), British Isles 1.30, Nova Scotia 1.17-1.36, Ungava 1.37; gains Midwest 0.94,
Amur 0.95, Okhotsk 0.95, Manitoba 0.96. Cause: at 60 deg the December sun is only ~20 W m-2, so 30-80 W m-2 reaches 50-55 deg.
Screen 2: thresholds 3 / 8 / 15 W m-2 (true polar night).
Screen 2 (screen2.txt): d3 obj 1.0127, d8 1.0296, d15 1.0603 (FAIL); sentinel S 1.024 / 1.012 / 0.989 but Kolyma box s 2.3-2.6.
Kolyma monthly: d30 January -29.4 C (obs -33.8, r65 -9.6), winter rain 12 mm (obs 10) -- close to Earth. d3 January -20.3 with
52 mm of January rain (obs 10, r65 2): the ice edge at the coast makes a false winter storm zone.
British Isles winter 1.5-3 C colder at every threshold (Jan 3.8 -> 2.3 / 0.9): the Norwegian Sea north of 66 N must be freezing,
i.e. the model's water there is at freezing point (the e127b air gate hid a too-cold SST). Checking January SST vs WOA (icemap).
Nordic Seas, January (icemap, british_isles box, d3): model SST -2 C at 63-67 N west of ~10 W (Iceland Sea / Denmark Strait /
Irminger) and -2..+1 at 67 N in the Norwegian Sea; WOA18 +5..+7 and +2..+7. Ice 0.9 there under d3. The model's Nordic Seas are
5-8 C too cold (sst_offset -4.4 global; the warm-current term reaches only the Norwegian coast): no North Atlantic Drift into a
semi-enclosed polar sea. The e127b air gate hid this. For r70: a poleward ocean-heat term into seas open to a large basin.
Screen 3: e167 + e155 sea_ice_broad_km (freeze only where the broad sea is at freezing): b30 (30 W m-2, 500 km), b15, b30w (800 km).
Screen 3 (screen3.txt): b15 obj 1.0092 (sentinel 0.991, Kolyma box 2.30: the coastal storm edge again), b30w obj 1.0142
(sentinel S 0.893, T -19 %; Kolyma T 11.6 -> 5.0, Antarctic 14.1 -> 10.8; max sentinel box Yukon 1.125; dev harm Ungava 1.078,
Okhotsk 1.063, Nova Scotia 1.050), b30 obj 1.0286. The broad-sea gate removes most of the Nordic/Drake harm (British Isles and
Patagonia gone from the worst list). b30w is the largest sentinel gain recorded, but the dev pool scores the polar gain only through a
few boxes and its 1-8 % mid-latitude cost in full: it cannot pass M3 as the pool stands. Parked pending the owner's decision on
adding Arctic/Antarctic boxes (spent sets PP-SS) to the dev pool; otherwise into the r70 joint refit with a Nordic ocean-heat term.

## Policy v8 re-score (145 regions, retired_d added)
b30w: S145 0.9665 (retired_d 0.935, T -9 %, P -4 %), dev6 q95 0.988, but finalist obj 1.0596: tail bk_69n_26w (E Greenland,
1,200 m) 1.93, bk_63n_47w (SW Greenland, 2,264 m) 1.41, bk_50n_139e (Tatar Strait) 1.22. E Greenland January -32.8 C vs obs
-15.3 (r65 -13.5): the air over the new sea ice relaxes to the frozen land (the ice sheet); real sea-ice air is milder (ocean
heat through the ice, leads). Tatar Strait: winter rain 3-4 mm vs 19-21 obs. h40: obj 1.0098 (S145 0.9956).
Screen 4: b30w with sea_ice 0.7 / 0.5 (ice-air coupling) and 0.7 + broad 1200 km.
Screen 4: s07 (b30w + sea_ice 0.7): obj 1.0406 (S145 0.9751; E Greenland 1.54, SW Greenland 1.25, Tatar 1.215), sentinel 0.920,
Kolyma T 6.66: weaker ice-air coupling treats the symptom and gives back polar gain. s05/s07b not run (screen crashed on untagged
regimes; fixed in screen_v5.py).
e168 (sea_ice_open_km / _share 0.75): no polar-night freezing where the sea share along the meridian equatorward is high AND the
band 10 deg equatorward has >= 20 % land (continent-walled basins with warm boundary currents; the Southern Ocean, 2 % land at
50-60 S, still freezes). Equatorward sea share at >63 deg, 800 km: E Greenland median 0.93, SW Greenland 0.93, Kolyma 0.51,
Great Bear coast 0.24. Screen 5: b30w + e168 800 / 1500 km.
Screen 5: o800 obj 1.0306 (S145 0.9718; Bering coast bk_68n_166e 1.549, SW Greenland 1.241, Tatar 1.215), sentinel 0.917,
Kolyma T 7.14; o1500 obj 1.0395. e168 clears E Greenland but stops the Bering-coast freezing (the open Bering Sea equatorward).
Tatar 1.215 is the same in every variant: it comes from e155 broad 800 km, not e167. -> W34 joint sea-ice refit (plan_W34.json).
