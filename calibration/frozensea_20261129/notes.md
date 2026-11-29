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
