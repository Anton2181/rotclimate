# e165 sea_ice_hold (29 Nov 2026)
Cause: r64e's model sea in mid-June is 6-13 C warm in southern Hudson / James Bay (ice-covered ~0 C observed): the
sea warms on the open ocean's spring curve with no memory of the winter ice. e165 stores sea_ice_hold x the freezing
degree-days of the air over ice; the sea's warmth above -1.8 C melts it; water held at -1.8 C (and cover on) until gone.
screen1 vs r64e: 0.05 obj 1.006 (Ungava 0.955, Nova Scotia 0.957, Manitoba 0.977, Hokkaido 0.984; u2_52s_71w 1.088);
0.10 obj 1.061 (Nova Scotia 0.806, Manchuria 0.956; u2_52s_71w 1.79, Ungava 1.07 now too cold);
0.20 obj 1.103. Blocker: the model's false Southern Ocean ice at 52-56 S (sea too cold, see southocean_20261129)
stores ice too. screen2: combined with the 50 S warm-sea term (l50xx).

## screen2: e165 + 50 S warm sea (l50xx) vs r64e
i05l obj 0.9975 (S97 0.9960 [0.9914, 0.9998]); i07l 0.9983; i10l 1.0020. The warm sea removes the false 52-56 S ice.
Finalist i05l: u2_52s_71w 0.897, NZ 0.924, Ungava 0.955, Nova Scotia 0.957, Manitoba 0.977, Hokkaido 0.984;
worst Canadian prairies 1.015, Victoria 1.006. dev6 PASS: S 0.9960, T -0.0072, P -0.0007, q95 0.9998, regimes <= 1.000.

## fine28 PASS (S28 0.9783, P -4.4 %); sentinel PASS (S 1.0013 <= 1.01, max box sn_53n_128e 1.005)
## Sealed PP (declared, ONE paired run): FAIL — S 1.0001 (T +2.6 %, P -2.5 %), q05 0.973. Not adopted; PP spent.
Diagnosis (post hoc, not for reuse): the loss is one box, bk_63n_47w (SW Greenland coast): T MAE 2.63 -> 3.83,
bias -1.26 -> -3.72 C; Iceland bk_64n_19w -0.3 C. Gains: Bering bk_64n_177e (bias +3.13 -> +1.50), Sakhalin
bk_50n_139e, East Greenland bk_67n_35w. The real Labrador / SW Greenland sea stays open (West Greenland Current);
the model's sea there is too cold and freezes, and e165 stores that false ice into summer, like the false 52-56 S ice.
Next (r65 or a new candidate): grow the store only under air far below freezing (the enclosed-sea cold of Hudson
Bay, Okhotsk, Bering: < -10 C), or fix the cold subpolar North Atlantic sea first. e165 code stays (off by default).

## e165b enclosure gate (screen3, + 50 S warm sea) vs r64e
e05_4 (hold 0.05, enclosed 0.4): obj 0.9966, S97 0.9956; Ungava 0.883 (bias +0.83 -> +0.01), S Patagonia 0.897, NZ 0.924,
Manitoba 0.976, Nova Scotia 0.989; worst prairies 1.008, Victoria 1.006. e08_4 0.9969, e05_3 0.9976.
dev6 PASS: S 0.9956, T -0.87 %, P -0.02 %, q95 0.9995, regimes <= 1.000.

## fine28 PASS (0.9786); sentinel PASS (S 1.0034, max box 1.002)
## Sealed QQ (B5, declared, ONE paired run): FAIL — S 1.0193 (T +1.2 %, P +2.7 %), q05 0.998. Not adopted; QQ spent.
Diagnosis (post hoc): the loss is the two East Antarctic coast boxes bk_67s_94e (bias +25.8 -> +27.7 C) and bk_68s_84e
(+19.7 -> +20.9): the 50 S warm-sea term (e163c) has no poleward end and warms the Antarctic coastal sea (real: at freezing).
Hudson Bay boxes gain in T (bk_60n_95w +3.51 -> +2.79, bk_66n_85w +5.44 -> +4.62, bk_68n_93w +8.36 -> +7.80) but get wetter
(+35 / +33 / +19 mm). Fix needed: fade e163c out poleward of the Antarctic sea-ice edge (~60 S).
LARGER FINDING: r64e is +20..+26 C warm on the Antarctic coast and +5..+9 C on high-Arctic coasts (bk_68n_166e +8.7,
bk_68n_93w +8.4, bk_67n_140e +6.1, bk_66n_85w +5.4): the polar boxes dominate any B5 draw. This is an open issue.

## e163d poleward fade (sst_ocean_lat1) on e05_4, vs r64e
f58 (fade 58 -> 64 S): finalist 0.9965, dev6 0.9955 (q95 0.9995) PASS, fine28 0.9786 PASS, sentinel 1.0023 (max 1.005) PASS.
Antarctic sentinel sn_69s_46e T MAE 14.12 -> 14.55 (e05_4 without fade: -> 14.95): halved, not removed. Screening f54, f52.
