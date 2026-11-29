# e129 / e161 screens vs r64d

- e129 (pole_frozen_sea): data/cache/earth/frozen_sea_1deg.npz was missing, so e129 was a silent no-op.
  Built it with `scripts/make_frozen_sea.py data/cache/earth/woa18_sst_1deg.npz`. Its presence changes every
  region's case_identity hash, so a candidate no longer pairs with ref64d ("paired geography differs").
  The file is parked as frozen_sea_1deg.npz.off until e129 gets a reference rebuilt with it present.
- e161 (subsidence_warming_land_maxlat): screen_e161.txt.
