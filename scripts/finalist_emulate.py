import json,sys,numpy as np
from pathlib import Path
sys.path.insert(0,'scripts')
from finalist import objective, PARTS
from gate_v3 import paired, score
plan=json.load(open(sys.argv[1])); runs=Path(plan['out'])/'runs'
knobs=list(plan['knobs']); lo=np.array([plan['knobs'][k][0] for k in knobs]); hi=np.array([plan['knobs'][k][1] for k in knobs])
X=[];Y=[];Sv=[];names=None
for d in sorted(runs.iterdir()):
    if d.name=='w1_base' or not (d/'candidate_params.json').exists(): continue
    try: R,C=paired(d,plan.get('reference_name','r65'),None,PARTS)
    except Exception as e: continue
    p=json.load(open(d/'candidate_params.json'))
    names=names or sorted(R)
    if sorted(R)!=names: continue
    si=[0.5*C[n]['temperature']['monthly_mae_C']/R[n]['temperature']['monthly_mae_C']+0.5*C[n]['rain']['loss']/R[n]['rain']['loss'] for n in names]
    X.append((np.array([p[k] for k in knobs])-lo)/(hi-lo)); Y.append(si); Sv.append(score(R,C,list(R))['S'])
X=np.array(X);Y=np.array(Y);Sv=np.array(Sv)
print('runs',len(X),'corr S vs mean si',np.corrcoef(Sv,Y.mean(1))[0,1], 'S/mean', (Sv/Y.mean(1)).mean())
from sklearn.gaussian_process import GaussianProcessRegressor as G
from sklearn.gaussian_process.kernels import RBF,WhiteKernel,ConstantKernel as Ck
import warnings; warnings.filterwarnings('ignore')
def fit(y):
    g=G(Ck(1.0)*RBF(np.ones(len(knobs))*0.5,(0.05,10))+WhiteKernel(1e-4,(1e-7,1e-1)),normalize_y=True,n_restarts_optimizer=1); g.fit(X,y); return g
gS=fit(Sv)
# emulate only regions that ever exceed 1.05
idx=[i for i in range(len(names)) if Y[:,i].max()>1.03]
print('tail regions',len(idx))
gs={i:fit(Y[:,i]) for i in idx}
def obj(Z):
    S=gS.predict(Z); T=np.stack([gs[i].predict(Z) for i in idx],1)
    ex=np.sort(np.maximum(T-1,0),1)[:,::-1][:,:5]
    return S+0.25*ex.mean(1),S,T
# LOO-ish check on training points
o,_,_=obj(X); print('train emulated obj min',o.min())
rng=np.random.default_rng(1); Z=rng.random((40000,len(knobs)))
o,S,T=obj(Z); best=np.argsort(o)[:400]
# local refine
for it in range(3):
    seeds=Z[best[:50]]; Z2=np.clip(np.repeat(seeds,200,0)+rng.normal(0,0.05/(it+1),(50*200,len(knobs))),0,1)
    Z=np.vstack([Z[best],Z2]); o,S,T=obj(Z); best=np.argsort(o)[:400]
# pick 8 diverse
pick=[]
for b in best:
    if all(np.linalg.norm(Z[b]-Z[c])>0.06 for c in pick): pick.append(b)
    if len(pick)==8: break
out=[]
for b in pick:
    v={k:float(lo[j]+Z[b][j]*(hi[j]-lo[j])) for j,k in enumerate(knobs)}
    tops=sorted([(names[idx[j]],T[b][j]) for j in range(len(idx))],key=lambda x:-x[1])[:3]
    print(round(o[b],4),round(S[b],4),{k:round(x,2) for k,x in v.items()},[(n,round(t,3)) for n,t in tops]); out.append(v)
json.dump(out,open(sys.argv[2],'w'),indent=1)
