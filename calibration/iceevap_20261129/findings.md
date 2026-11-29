# e166 sea_ice_evap (2026-11-29)
Sea ice never touched the moisture code: over frozen Hudson Bay the evaporation target was saturation at ~-6 C (SST -1.8 moved
0.18 of the way to -25 C air), ~3x saturation at the air. e166 blends the target toward saturation at min(T_col, SST) by ice cover.
Screen vs r65 (screen1.txt): ie05 S97 0.9999, finalist obj 1.0018; ie10 S97 1.0007, obj 1.0051.
Ungava rain Jan/Feb/Dec: r65 59/52/61 -> ie05 44/39/48 -> ie10 25/23/32 (obs 18/16/29); summer unchanged 21-32 vs 35-64.
Hurts: Okhotsk u2_56n_135e (winter already 5-9 vs 19 mm), Manitoba u_53n_92w, Hokkaido. Cold land is too dry in winter almost
everywhere except Ungava; ice_saturation already 1.0 (full ice-phase). Next: W33 joint refit (plan_W33.json).

## h40 (W33 w1_043 + wet_cooling 0.40): FAILS sealed SS -> not adopted
Gates vs r65: finalist 0.9982, dev6 PASS, fine28 0.9900, sentinel S 1.0057 max 1.078 (Kolyma; all 3 Siberian boxes 1.04-1.08).
Sealed SS (B1,B2,B5 x12, ONE run): S 1.0013 (T -0.8 %, P +1.1 %), q05 0.9885 -> FAIL (needs S <= 1.0).
Boxes (diagnosis only, set spent): bk_66n_114w (Great Bear Lake tundra) 1.061 (T 4.50->4.63, P 0.224->0.245), bk_67n_176w (Chukotka)
1.016, bk_12s_41w 1.011; tropics 1.000-1.009; bk_60n_135e 0.968, bk_60n_70e 0.956 (boreal forest improves).
Reading: the boreal-forest and western-summer gains are real; the high Arctic tundra (66-70 N, polar MAE 4-14 C) gets worse, and
the dev pool has almost no boxes there (sentinel's Kolyma also worst). Next: put the polar warm bias first (Arctic/Antarctic winter
+15-24 C) and give the dev pool Arctic boxes before more boreal tuning.
