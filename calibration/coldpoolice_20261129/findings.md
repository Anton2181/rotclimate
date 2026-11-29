# e162 cold_pool_ice: the e31 cold-pool shift from the model's own sea ice equatorward of 66 deg

Screens vs r64d:
- screen1: ci2/ci3/ci4 S97 0.9951/0.9928/0.9914; worst box bc_coast 1.007.
- screen2: ci6/ci8 run away in southern Patagonia (u2_52s_71w bias -2.7 -> -9.7 C). The model's own Southern Ocean
  freezes there (see calibration/southocean_20261129); e162 feeds back on that fake ice. Weight 4 is safe on the 97.
Finalist (M3): ci4 obj 0.9920 (penalty 0.0006). ci3 0.9932. so1l44c4 0.9982. so1l44 1.0063.
dev6 for ci4: PASS (S 0.9914, P -0.11%, all regimes <= 1.0).
Gains: Ungava 0.744 (T MAE 3.10 -> 1.54), Manitoba u_53n_92w 0.865, Nova Scotia 0.954, NW Ontario 0.970,
inland Okhotsk, Hokkaido. No west-east trade (Krasnoyarsk, Volga unchanged).
