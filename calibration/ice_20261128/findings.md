# Frozen-sea coasts (r64b), 28 Nov 2026

Source: the r64b residual ranking over all 118 reference boxes. The two worst are sentinel boxes
(sentinel = harm check, not blind; any fix must pass the dev pool and a fresh bank draw on its own).
- sn_69n_156e (Kolyma lowland, East Siberian Sea coast): T mae 11.4, range -23 C, anomaly r -0.69.
  Jan sim -9.4 vs obs -33.8; summer right. Stage taps: land equilibrium -21 C, 'air' -9 C: the heat
  solve pulls the coast toward the sea, whose air relaxes to -1.8 C water because ice hardly forms.
- Cause: e127b gate. Ice needs SST < -1 C AND the air over the sea below sea_ice_air_c (-6.26, full
  10 K lower). The air over the sea is warmed by its own open water -> feedback (the one e139 named).
  W17 refit set e139 sea_ice_land_gate to 0.
- Kolyma probes (Jan..Dec):
  sea_ice_air_c 0      Jan -22.0, Oct -3.5, Nov -9.4  (Jan back to the land equilibrium)
  sea_ice_land_gate 3  Jan -17.8
  sea_ice_land_gate 1  Jan -12.5
  Remaining: autumn freeze-up late (SST gate at -1 C) and the land equilibrium itself 12 C warm
  (NE Siberian cold pole missing from zonal + continental).
- Screen: output/ice_20261128 (ic0, ic3, lg3 vs r64b).

## Screens vs r64b (S97, dev+retired+tropical+sealed parts)
ic0 1.0053 | ic3 1.0001 | lg3 0.9993 | b3ic0 1.0042 | b6ic0 1.0020 | b3lg3 0.9994  (ice gates alone: neutral-to-worse;
harm in BC coast, British Isles, Chilean fjords u2_52s_71w).
Root: the model's sea near southern Chile is 4.5 C below WOA18 all year (open sea too); the EBM zonal sea vs WOA18
(annual, r64b offsets): north 52/58/64 N -3.1/-5.5/-6.7 C, south 46/52/58 S -2.5/-3.7/-3.4 (winter range +2-4 too
large), tropics -0.9..-1.7. Zonal scan: ocean_transport 0.5 + offset +1.5 brings 0-58 deg within ~+-1.5 C.
o3 (ot 0.3, off -3.5) 1.0080 | o5 (0.5, -2.93) 1.0353 | o5i 1.0334: Chile 0.84, BC 0.84, Amazon 0.79-0.87 better;
W Europe 1.5-2.0, Victoria 1.35-1.57, SW Australia, British Isles +2-2.8 C warm (coastal currents tuned on the cold sea,
subpolar_current 9.2 C). -> W28 joint refit (plan_W28.json).

## Antarctic sentinel sn_69s_46e (Enderby Land, mean elev 2170 m), r64b, 28 Nov
Sea-level-equivalent air (local months): model winter -13..-15 C vs observed -28..-30;
summer +1.2..+1.6 vs -8.7. Stage taps: zonal summer +10 C, continental +14.7, wet_cooling
brings it to +4, snow albedo (e16, 2.0 K per full cover per 480 W m-2) only ~-0.5 K.
Snowpack (Result.snow) reaches ~100 mm in late winter and melts to 0 in summer.
Cause: no ice-sheet surface. Fresh snow / ice albedo ~0.8 vs ~0.2 (~300 W m-2 less
absorbed under polar summer sun, ~10+ K) is absent; e16 was fitted on seasonal,
forest-masked snow. Runs are one year + 117-day primer, so a snowpack never persists
from year to year and a swe-depth glacier test cannot trigger (bootstrap).
Options (not done): (a) world-legal ice mask from the world generator / a multi-year
snow memory, then a glacier albedo term; (b) unforested-snow albedo (tundra/ice) vs
forest-masked. Antarctica is only in the sentinel (harm check), not in any score;
deferred to the r70 rebuild scope.
