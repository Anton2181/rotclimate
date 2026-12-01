# W39 + e185f/e185g winter westerly widening vs r69: sealed AAA FAIL -> not adopted, r69 stands

e185f (1 Dec 2026): winter sea ice counts as land in the e185b land share (westerly_winter_ice) and a land-share cutoff
(westerly_winter_land_max, ramp 0.15). Single boxes: Ungava/NWT/Baffin back to ~r69 at cutoff 0.75; BC/W Alaska keep gains.
Screens (column_upwind off): n75 S142 0.9962 finalist 1.0023; n80 1.0033; n75c62 1.0032 (SW Greenland, W Europe, Chukotka).
W39 Sobol (width 8-32, max_lat 58-68, land_max 0.55-1, ice 0-1): best obj 1.0015 (w1_021); emulator LOO rmse 0.0007,
sensitivity land_max 0.36, max_lat 0.27, ice 0.21, width 0.16. Emulated em2 (22.5, 65.8, 0.61, 0.03) finalist 1.0003.
e185g westerly_winter_core (keep the jet's equatorward half): western Europe 1.029 -> 1.020.
g658 = em2 + core: finalist 0.9997 (S142 0.9951), dev6 0.9951 [0.9914, 0.9984] PASS, fine28 1.0031 PASS,
sentinel 0.9988 (max 1.002) PASS. Declared AAA (calibration/ppe_20261123/W39_records/declaration_AAA.json).

Sealed AAA (HL bank H2,H3 x12), ONE paired run: S 1.0085 [q05 0.9947, q95 1.0338], T +2.8 %, P -1.1 % -> FAIL.
Okhotsk coast hl_61n_155e 1.139 (rain loss 0.206 -> 0.252), Anadyr/Koryak hl_62n_172e 1.073 (T better 2.28 -> 1.89,
rain 0.357 -> 0.470), S Greenland hl_60n_43w 1.042 (T 5.28 -> 6.45), Ungava-east hl_68n_67w 1.030; W Alaska interior
hl_66n_153w 0.995, Kolyma hl_64n_146e 0.986; 5 boxes unchanged. The widened winter westerlies dry the NE Asian Pacific
coasts (offshore flow from Siberia) and cool S Greenland: the gains on the development pool (W Alaska, Chukotka coast,
BC) do not transfer. The e185 line is overfitted to the pool; leave its knobs (e185-e185g) to the joint recalibration.
AAA spent. HL bank left: H1 9, H2 7, H3 12.
