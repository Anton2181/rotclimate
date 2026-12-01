import json, sys
sys.path[:0] = ['/home/user/rotclimate']
import numpy as np
from rotclimate import earth
from rotclimate.config import Params
from rotclimate.model import ClimateModel
R = '/home/user/rotclimate/'
for f in ['calibration/retired_d_20261129/regions.json', 'calibration/current_climate_reference_20261127/regions.json', 'calibration/sealed_20261123S18/regions.json', 'calibration/sealed_20261124U18/regions.json', 'calibration/sealed_20261122r/regions.json', 'calibration/tropical_check_20261122t/regions.json']:
    earth.REGIONS.update(json.load(open(R + f)))
b = json.load(open(R + 'calibration/local_accuracy_20261023/r71_params.json')); b.update(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})
P0 = Params(**b); c = earth.region_case(sys.argv[1], 56, 1100); g = c.grid
p = earth.earth_params(P0, c).replace(steps_per_year=P0.steps_per_year)
m = ClimateModel(p, grid=g); SST = {}
m.tap = lambda k, d, a: SST.__setitem__(d, np.array(a, float).copy()) if k == 'sst' else None
m.run(); yd = p.year_days
sea = ~g.land
dist = __import__('scipy.ndimage', fromlist=['x']).distance_transform_edt(sea) * g.cell_km
near = sea & (dist < 400)          # sea cells within 400 km of land
w = np.load(R + 'data/cache/earth/woa18_sst_1deg.npz'); wl, wo, ws = w['lat'], w['lon'], w['sst']
lon = c.lon
ilat = np.clip(np.round((np.asarray(g.lat) - wl[0]) / (wl[1] - wl[0])).astype(int), 0, len(wl) - 1)
ilon = np.clip(np.round(((lon + 180) % 360 - 180 - wo[0]) / (wo[1] - wo[0])).astype(int), 0, len(wo) - 1)
mod = np.zeros(12); n = np.zeros(12)
for d, a in SST.items():
    k = int((d % yd) / yd * 12); mod[k] += np.nanmean(a[near]); n[k] += 1
mod /= np.maximum(n, 1)
obs = np.array([np.nanmean(ws[k][ilat[near], ilon[near]]) for k in range(12)])
print('%-12s model SST ' % sys.argv[1] + ' '.join('%5.1f' % x for x in mod))
print('%-12s WOA   SST ' % '' + ' '.join('%5.1f' % x for x in obs))
