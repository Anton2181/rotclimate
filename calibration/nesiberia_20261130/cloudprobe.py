import json, sys
sys.path[:0] = ['/home/user/rotclimate']
import numpy as np
from rotclimate import earth
from rotclimate.config import Params
from rotclimate.model import ClimateModel
R = '/home/user/rotclimate/'
for f in ['calibration/retired_d_20261129/regions.json', 'calibration/sealed_20261122r/regions.json', 'calibration/tropical_check_20261122t/regions.json', 'calibration/current_climate_reference_20261127/regions.json', 'calibration/sealed_20261124U18/regions.json', 'calibration/sealed_20261123S18/regions.json']:
    earth.REGIONS.update(json.load(open(R + f)))
b = json.load(open(R + 'calibration/local_accuracy_20261023/r72_params.json')); b.update(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})
P0 = Params(**b); c = earth.region_case(sys.argv[1], 56, 1100); g = c.grid
p = earth.earth_params(P0, c).replace(steps_per_year=P0.steps_per_year)
m = ClimateModel(p, grid=g); ii, jj = np.nonzero(g.inmap & g.land); m.trace_cells = (ii, jj); m.trace = []
m.run(); yd = p.year_days
FC = np.zeros(12); RH = np.zeros(12); n = np.zeros(12)
for t in {t['day']: t for t in m.trace}.values():
    k = int((t['day'] % yd) / yd * 12)
    rh = np.clip(t['W'] / np.maximum(t['Ws'], 1e-6), 0, 1)
    fc = np.clip(0.2 * np.sqrt(np.clip(t['P'], 0, 10)) + np.clip((rh - 0.3) / 0.7, 0, 1) ** 2, 0, 1)
    FC[k] += fc.mean(); RH[k] += rh.mean(); n[k] += 1
FC /= np.maximum(n, 1); RH /= np.maximum(n, 1)
lat = np.asarray(g.lat)[ii, jj] if np.ndim(g.lat) == 2 else np.asarray(g.lat)[ii]
lon = np.asarray(c.lon)[ii, jj]
r = np.clip(((90 - lat) * 12).astype(int), 0, 2159); q = np.clip(((lon + 180) % 360 * 12).astype(int), 0, 4319)
days = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]); OF = np.zeros(12); ORH = np.zeros(12)
for k in range(12):
    P = earth._wc("prec", k + 1)[r, q] / days[k]; T = earth._wc("tavg", k + 1)[r, q]; e = earth._wc("vapr", k + 1)[r, q]
    rh = np.clip(e / (0.6112 * np.exp(17.67 * T / (T + 243.5))), 0, 1); ok = np.isfinite(rh) & np.isfinite(P)
    OF[k] = np.mean(np.clip(0.2 * np.sqrt(np.clip(P[ok], 0, 10)) + np.clip((rh[ok] - 0.3) / 0.7, 0, 1) ** 2, 0, 1)); ORH[k] = rh[ok].mean()
dj = [11, 0, 1]
print('%-12s DJF cloud model %.2f obs %.2f | rh model %.2f obs %.2f | Jan cloud %.2f/%.2f' % (sys.argv[1], FC[dj].mean(), OF[dj].mean(), RH[dj].mean(), ORH[dj].mean(), FC[0], OF[0]))
