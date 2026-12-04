import json, sys, collections
from pathlib import Path
import numpy as np
ROOT=Path('/home/user/rotclimate'); sys.path.insert(0,str(ROOT/'scripts'))
from finalist import PARTS, policy_errors, error_scores, harm_penalty
from gate_v3 import paired, score
camp=collections.defaultdict(list)
for f in ROOT.glob('output/**/finalist.json'):
    d=f.parent
    refs={p.name[:-len('_dev31')] for p in d.glob('*_dev31') if not p.name.startswith('candidate')}
    if len(refs)!=1: continue
    ref=refs.pop()
    try: R,C=paired(d,ref,None,PARTS)
    except Exception as e: continue
    if len(R)<90: continue
    names=list(R)
    c=policy_errors(C,names); r=policy_errors(R,names)
    S=score(R,C,names)['S']; _,reg=error_scores(c,r)
    lt=np.log(c[:,0]/r[:,0]); lp=np.log(c[:,1]/r[:,1])
    G=float(np.exp(0.5*lt.mean()+0.5*lp.mean()))
    camp[(str(d.parent.relative_to(ROOT)),ref)].append(dict(d=d.name,S=S,obj=S+float(harm_penalty(reg)),G=G,
        Gpen=G+float(harm_penalty(reg)),frac_better=float((reg<1).mean()),frac_worse=float((reg>1.01).mean())))
out=[]
for k,v in sorted(camp.items()):
    if len(v)<2: continue
    a=min(v,key=lambda x:x['obj']); b=min(v,key=lambda x:x['G'])
    out.append(dict(campaign=k[0],ref=k[1],n=len(v),fin_obj=a,fin_G=b,agree=a['d']==b['d']))
json.dump(out,open(sys.argv[1],'w'),indent=1)
print(len(out),'campaigns;',sum(o['agree'] for o in out),'agree')
for o in out:
    if not o['agree']:
        a,b=o['fin_obj'],o['fin_G']
        print(f"{o['campaign'][-40:]:40s} n{o['n']:3d} obj-pick {a['d']:10s} S{a['S']:.4f} G{a['G']:.4f} w{a['frac_worse']:.2f} | G-pick {b['d']:10s} S{b['S']:.4f} G{b['G']:.4f} w{b['frac_worse']:.2f}")
