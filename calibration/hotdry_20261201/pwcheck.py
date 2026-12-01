import json, sys
sys.path[:0] = ['/home/user/rotclimate']
import numpy as np
from rotclimate import earth
from rotclimate.config import Params
from rotclimate.model import ClimateModel
R = '/home/user/rotclimate/'
for f in ['calibration/retired_d_20261129/regions.json', 'calibration/sealed_20261122r/regions.json', 'calibration/tropical_check_20261122t/regions.json', 'calibration/current_climate_reference_20261127/regions.json', 'calibration/sealed_20261124U18/regions.json', 'calibration/sealed_20261123S18/regions.json']:
    earth.REGIONS.update(json.load(open(R + f)))
b = json.load(open(R + 'calibration/local_accuracy_20261023/r71_params.json'))
P0 = Params(**b); c = earth.region_case(sys.argv[1], 56, 1100); g = c.grid
p = earth.earth_params(P0, c).replace(steps_per_year=P0.steps_per_year)
m = ClimateModel(p, grid=g); ii, jj = np.nonzero(g.inmap & g.land); m.trace_cells = (ii, jj); m.trace = []
m.run(); yd = p.year_days
W = np.zeros(12); n = np.zeros(12)
for t in {t['day']: t for t in m.trace}.values():
    k = int((t['day'] % yd) / yd * 12); W[k] += float(np.mean(t['W'])); n[k] += 1
W /= np.maximum(n, 1)
obs = np.asarray(g.obs_pw)[:, ii, jj].mean(1) if g.obs_pw is not None else np.full(12, np.nan)
print('%-12s model W ' % sys.argv[1] + ' '.join('%5.1f' % x for x in W))
print('%-12s NCEP PW ' % '' + ' '.join('%5.1f' % x for x in obs))
