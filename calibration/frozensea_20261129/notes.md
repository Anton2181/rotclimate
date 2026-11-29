# e129 / e161 screens vs r64d

- e129 (pole_frozen_sea): data/cache/earth/frozen_sea_1deg.npz was missing, so e129 was a silent no-op.
  Built it with `scripts/make_frozen_sea.py data/cache/earth/woa18_sst_1deg.npz`. Its presence changes every
  region's case_identity hash, so a candidate no longer pairs with ref64d ("paired geography differs").
  The file is parked as frozen_sea_1deg.npz.off until e129 gets a reference rebuilt with it present.
- e161 (subsidence_warming_land_maxlat): screen_e161.txt.

## e161 result (screen_e161.txt): park for the r65 joint recalibration
sw18: S97 0.9984 [0.9963, 1.0003], P +0.0%. Gains: north India 0.977, Iran 0.985, Algeria 0.980, Mexico 0.977, Texas 0.984.
Losses: s2_23s_67w 1.027, u3_11n_18e 1.017, Chile 1.015.
sw16: S97 0.9983, with a worst box of 1.053. The estimated finalist obj is about 1.002-1.008 (> 1), so e161 cannot be adopted alone.
Keep it default-off and include it in the r65 refit.

## e129 result (screen_e129.txt; reference r64d re-run with the frozen-sea cache present: output/ppe_20261129/ref64d_fs)
fs5: S97 1.0012. fs10: 1.0067. fs20: 1.0281. All REJECTED. It is the same east-west trade as under r55:
the east improves (Ungava u2_59n_76w 0.94/0.89/0.84, Manitoba u_53n_92w, Nova Scotia, Manchuria, Korea), while the west interiors,
already too cold, get colder (Krasnoyarsk u2_58n_95e 1.19/1.42/1.91, Kazakh steppe, Volga, BC coast).
Reading: the 2,000 km poleward fetch reaches the Kara Sea / Arctic pack from Siberia, which the zonal latitude climate already
contains. The anomaly is frozen sea far south of its latitude's norm (Hudson Bay 55-63 N, Okhotsk, Bohai).
Lead for r65: a world-legal frozen sea taken from the model's own sea-ice cover (ice_state), counted only where it lies
equatorward of the latitude's zonal ice edge. The WOA-derived chi_pole_ice is an Earth-only observed field and should not be extended.
The cache is parked again as data/cache/earth/frozen_sea_1deg.npz.off, so runs pair with ref64d.
