import json, sys, numpy as np
from pathlib import Path
sys.path.insert(0, "scripts")
from finalist import paired, PARTS
K=['eddy_heat','subsidence_warming_land_maxlat','land_stable_rate','maritime_mean','sst_ocean_lat0','sst_ocean_offset','sst_damping_ocean']
runs=sorted(Path('output/ppe_20261129/W31/runs').glob('w*'))
X=[];Y={}
for d in runs:
    try: R,C=paired(d,'r64e',None,PARTS)
    except Exception as e: continue
    p=json.load(open(d/'candidate_params.json')); X.append([p[k] for k in K])
    for n in R:
        Y.setdefault(n,[]).append(0.5*C[n]["temperature"]["monthly_mae_C"]/R[n]["temperature"]["monthly_mae_C"]+0.5*C[n]["rain"]["loss"]/R[n]["rain"]["loss"])
X=np.array(X); Xs=(X-X.mean(0))/X.std(0); A=np.c_[np.ones(len(X)),Xs]
for n in sys.argv[1:]:
    y=np.array(Y[n]); b=np.linalg.lstsq(A,y,rcond=None)[0]
    print(f"{n:14s} mean {y.mean():.3f} min {y.min():.3f} | "+" ".join(f"{k[:10]} {v:+.3f}" for k,v in zip(K,b[1:])))
