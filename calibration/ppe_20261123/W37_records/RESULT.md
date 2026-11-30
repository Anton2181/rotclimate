# W37 (e185/e185b/e185c + e184 joint refit vs r69): FAIL

33 points, 0 failed. Best S55 0.9915 (w1_031). Emulator LOO rmse 0.0010, corr 0.974;
sensitivity column_upwind_km 0.34, column_upwind 0.25, westerly_winter_width 0.22, max_lat 0.19.

Finalist (r69) top 8, all > 1:
w1_029 1.0193, w1_004 1.0229, w1_019 1.0257, w1_003 1.0284, w1_031 1.0287, w1_015 1.0288, w1_007 1.0476, w1_011 1.0575.
Worst box in every one: East Greenland bk_69n_26w (1.16-1.43); then NWT bk_62n_122w, Hudson u2_59n_76w.

Diagnosis (w1_029 vs r69, bk_69n_26w): seasonal range error 5.6 -> 8.8 C, monthly MAE 1.67 -> 2.36 C,
rain 140 -> 121 mm (obs 906). The local land share of e185b does not see the ice sheet / continent UPWIND.
Next: e185d westerly_winter_upwind_km (land share = max(local, share this far upwind)).
