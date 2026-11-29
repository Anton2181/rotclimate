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
