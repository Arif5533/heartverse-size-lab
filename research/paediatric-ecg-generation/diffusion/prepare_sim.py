"""Simulator pretraining set for arm B: ECGs from ../vcg-simulator, processed exactly like the real data
(Stage 1 cleaning, 8 independent leads, 256 Hz) and measured with the Stage 1 pipeline (targets for conditioning).

Mix: 40% sinus, 10% sinus tachycardia, 10% sinus bradycardia, 20% PAC, 20% PVC; ages uniform 1-14.99; sex 50/50.
Seeds 300000+ (disjoint from the simulator's own validation seeds).

  python3 prepare_sim.py [n]   -> data/sim.npz, data/sim.csv, data/sim_features.csv
"""
from pathlib import Path
import csv,json,sys
import numpy as np
from scipy.signal import resample_poly
from multiprocessing import Pool
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT.parent/'age-profiles'));sys.path.insert(0,str(ROOT.parent/'vcg-simulator'))
import features as F
from prepare import IND,N,LABELS
MIX=[('sinus',.4),('sinus_tachycardia',.1),('sinus_bradycardia',.1),('pac',.2),('pvc',.2)]
TO_LABEL={'sinus':'normal','sinus_tachycardia':'sinus_tachycardia','sinus_bradycardia':'sinus_bradycardia','pac':'pac','pvc':'pvc'}
def one(job):
 from simulate import simulate
 i,age,male,rh=job;x,m=simulate(age,male,rh,seed=300000+i)
 f,_=F.measure({'record_id':f'sim{i}','signal':x.astype(float)})
 x8=resample_poly(np.stack([F.clean(s) for s in x])[IND],64,125,axis=1)[:,:N].astype('float16')
 return x8,{'record_id':f'sim{i}','age':age,'male':male,'rhythm':rh,**{l:int(TO_LABEL[rh]==l) for l in LABELS}},f
def main(n=16000):
 rng=np.random.default_rng(20261028);rh=rng.choice([r for r,_ in MIX],n,p=[p for _,p in MIX]);age=rng.uniform(1,14.99,n);male=rng.integers(0,2,n)
 with Pool(8) as p:res=p.map(one,[(i,float(age[i]),int(male[i]),str(rh[i])) for i in range(n)],chunksize=16)
 np.savez(ROOT/'data/sim.npz',x=np.stack([r[0] for r in res]))
 for name,k in [('sim.csv',1),('sim_features.csv',2)]:
  rows=[r[k] for r in res];keys=list(dict.fromkeys(c for r in rows for c in r))
  with (ROOT/'data'/name).open('w') as f:
   w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
 print('simulated',n,'measured',sum(r[2]['ok'] for r in res),dict(zip(*np.unique(rh,return_counts=True))))
if __name__=='__main__':main(int(sys.argv[1]) if len(sys.argv)>1 else 16000)
