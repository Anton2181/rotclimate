# Polar winter warm bias (29 Nov 2026, r64e)
Found on sealed QQ / sentinel: Antarctic coast boxes +20..+26 C (annual), sn_69s_46e (2,170 m) winter -22 vs -38 C;
Kolyma lowland sn_69n_156e Jan -9.6 vs -33.8 C (summer right). High-Arctic coasts +5..+9 C.
Screen: e128 inversion restricted to the polar night (snow_inversion_s 60/100, 6-10 K) vs r64e: obj 1.014-1.061.
Gains Amur s3_56n_124e 0.81, Manitoba 0.85, Okhotsk 0.86 (v10s100) but Ungava 1.15-1.48 and Yenisei 1.06-1.34 (both
already winter-cold): REJECTED (the same east/west trade as before). Ungava's winter is right (-1 C) beside Hudson Bay ice,
Kolyma's +24 C beside the East Siberian Sea: the Arctic coast error is sea ice not forming (air over half-open water).

## Kolyma: the East Siberian Sea does not freeze (icemap.py, mid-January, r64e)
Model sea at -1.8 C but ice mean 0.09 and air over it -2..-4 C (real: full ice, air ~-30): the e127b gate (freeze only with
the air over the sea below sea_ice_air_c -6.3) locks, since the open water keeps its air mild. Box-centre air -9.9 C (obs -34).
e139 sea_ice_land_gate 1.0: ice 0.32, centre -16.2; + sea_ice_air_c -3: ice 0.75, centre -23.2. Screen lgate vs r64e running.
Screen lgate vs r64e: g05 obj 1.0044, g10 1.0087, g10a3 1.0748. Gains Manitoba / NW Ontario 0.94, US Midwest 0.96, Amur 0.97,
Hokkaido 0.98 (g10); harm BC coast 1.07-1.10 (fjord ice), Volga 1.04, Nova Scotia 1.04 (rain); g10a3 false S-Ocean ice (u2_52s_71w 1.77).
Next: + e155 sea_ice_broad_km (off in r64e) to stop the fjord ice (lgateb).
