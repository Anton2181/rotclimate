# W37 (e185/e185b/e185c + e184 joint refit vs r69): FAIL

33 points, 0 failed. Best S55 0.9915 (w1_031). Emulator LOO rmse 0.0010, corr 0.974;
sensitivity column_upwind_km 0.34, column_upwind 0.25, westerly_winter_width 0.22, max_lat 0.19.

Finalist (r69) top 8, all > 1:
w1_029 1.0193, w1_004 1.0229, w1_019 1.0257, w1_003 1.0284, w1_031 1.0287, w1_015 1.0288, w1_007 1.0476, w1_011 1.0575.
Worst box in every one: East Greenland bk_69n_26w (1.16-1.43); then NWT bk_62n_122w, Hudson u2_59n_76w.

Diagnosis (w1_029 vs r69, bk_69n_26w): seasonal range error 5.6 -> 8.8 C, monthly MAE 1.67 -> 2.36 C,
rain 140 -> 121 mm (obs 906). The local land share of e185b does not see the ice sheet / continent UPWIND.
Next: e185d westerly_winter_upwind_km (land share = max(local, share this far upwind)).

## Follow-ups (30 Nov 2026), all vs r69, all FAIL finalist
e185d (upwind land share, westerly_winter_upwind_km): u600 obj 1.0275, u1000 1.0272 (S142 0.9916/0.9917); u1500 S142 0.9918,
v1000 (w30 cap71) S142 0.9903. No effect at East Greenland: on its 2340 km map the 1500 km land share is 0.29 locally and upwind.
Single-box isolation (bk_69n_26w): the damage is the polar-easterly band moving poleward with phi_p (even cap 64 hurts); e184
column_upwind is neutral there.
e185e (westerly_winter_polar_fixed, polar easterlies keep the unwidened profile): East Greenland fixed at cap 64
(T mae 1.70 vs 1.67). Screens (+ column_upwind 0.145/255): p62 S142 1.0004, p64 0.9993 (obj 1.0185), p66 0.9977 (obj 1.0225),
p64w30 0.9994. Gains: bc_coast (T 2.31->1.62, Ploss 0.479->0.431), Alaska bk_60n_159w/bk_63n_150w, Chukotka bk_64n_177e.
Losses: Ungava u2_59n_76w 1.11, NWT bk_62n_122w 1.11, Baffin bk_65n_68w 1.06-1.13.
No land-share measure (1500 km local/upwind, 300-500 km windows) separates BC/Alaska from NWT/Ungava/Baffin: Ungava's
upwind is Hudson Bay (open water in the mask, frozen in winter on Earth). Remaining idea: a winter-ice-aware upwind fetch.
Parked for the r70 joint recalibration (e185/e185b-e plus e184 as free knobs).
