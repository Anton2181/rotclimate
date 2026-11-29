# West-interior spring/summer cold under r65 (29 Nov 2026)
r64e/r65 bias (C): Volga Apr -4.9 May -5.3 Jun -4.3 Jul -2.7; Kazakh Apr -4.1; E Europe May -3.4; Yenisei Mar -4.0; BC Feb-Mar -5;
prairies Mar-Aug ~-3. Spring rain 1.4-1.8x observed (Volga, Kazakh, E Europe).
Volga land budget (lb_volga_r65.json, sea-level): April obs 7.2 vs air 1.0: zonal column 3.5 already cold, continental -2.7.
June obs 19.7 vs air 14.4: continental 20.2 matches, wet_cooling takes 6.9 C off (July 7.3): the summer error is wet cooling.
Screen wcap vs r65: wet_cooling_cap 6 / 5 / 4 (r65 8.0).

## 2026-11-29: why the wet-cooling cap hurts Ungava (after W32)
Stage budgets (r65 vs cap 4), July: Ungava continental 16.2 -> wet_cooling 13.3 (r65) / 14.7 (cap 4); air 12.5 / 14.3 vs obs_sl 12.0.
Volga July: 24.4 -> 17.8 (r65) / 21.2 (cap 4); air 18.7 / 21.1 vs obs_sl 21.5. Cap 4 fixes Volga, overheats Ungava.
Ungava's cap already binds at r65 because its soil is dry (wetness ~0.6 June, ~0.37 July). Cause: Ungava's rain season is inverted:
  model  Jan 59 Feb 52 ... Jun 21 Jul 26 Aug 32 Sep 32 ... Dec 61 mm
  obs    Jan 18 Feb 16 ... Jun 35 Jul 52 Aug 61 Sep 64 ... Dec 29 mm   (annual 437 vs 436, Spearman of months negative)
High-latitude survey (winter/summer rain ratio, model vs obs):
  * coasts by seasonally frozen seas too wet in winter: Ungava 2.18 vs 0.42, Baffin bk_65n_68w 1.56 vs 0.34, N Norway 0.85 vs 0.67
  * Siberian / Canadian interiors too dry in winter: Yenisei u2_58n_95e 0.05 vs 0.40, bk_57n_84e 0.05 vs 0.39, sn_53n_87e 0.07 vs 0.37,
    bk_66n_83e 0.13 vs 0.55; annual totals 30-55% low there.
  * Antarctic coasts inverted (bk_69s_115e 0.13 vs 4.78).
So the wet-cooling term is compensating for rain-seasonality errors. Next: fix winter moisture over freezing seas (ice should shut
evaporation) and the dry Siberian winter, then revisit the cap.
