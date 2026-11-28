# W28 CLOSED (FAIL at M3 finalist gate), 28 Nov 2026

Plan: plan_W28.json, 8 knobs (ocean_transport, sst_offset, subpolar_current,
current_strength, sst_damping, land_offset, sea_ice_air_c, sea_ice_broad_km), base r64b.
Wave 1: 49 points; wave 2: 12 emulator proposals (max waves used).

- Best S55: w2_005 0.9895; best obj (ppe): w2_007 0.9899.
- finalist.py vs r64b: no point has obj < 1. Best w2_000 obj 1.0168
  (S97 0.9906, penalty 0.026; worst t_13n_7w 1.15, t_2s_45w 1.12, s2_23s_67w 1.09).
  w2_003 1.0125 was best of first batch. All others 1.025-1.056.
- Recurring penalty boxes: NE Amazon coast (t_2s_45w, s_0s_50w up to 1.44),
  Sahel west (t_13n_7w), Victoria / SW Australia, W Europe.
- Key finding: the emulator drove ocean_transport to ~0.01-0.06 (range 0-0.6).
  Real lateral ocean heat transport is not accepted by the model's skill score once
  the coastal current terms are free; the aggregate gain is a land_offset/current
  retune that moves error into specific boxes. Not a physics fix.
- Sea_ice_broad_km sensitivity lowest (0.019): e155 stays at 0 (off).

Conclusion: r64b stays current. The zonal SST cold bias (WOA18: -1 to -7 C north of
40) remains, compensated by sst_offset/subpolar_current. Fixing it needs a structural
change that keeps NE Amazon / Sahel / SE Australia, not a knob refit.
