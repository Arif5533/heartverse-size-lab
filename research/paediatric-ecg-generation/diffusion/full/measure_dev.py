"""Measure development data for smoke tests and reference models (no hold-out or external data).

  /usr/bin/python3 measure_dev.py real-gen_val     # out/gen_val/real/real.csv (round-trip real reference)
  /usr/bin/python3 measure_dev.py real-gen_train   # out/gen_train/real/real.csv (reference for the age regressor, PCA, donors)
  /usr/bin/python3 measure_dev.py existing         # existing single-sample gen_val outputs of B and A28 (3 seeds each)
"""
import sys,glob
from pathlib import Path
import numpy as np
import common
from common import D,OUT,SETS,read_csv,write_csv,roundtrip
from measure_full import measure_array
EXISTING={'B':['runs/B','runs/B_s1','runs/B_s2'],'A28':['runs/A28_s20261028','runs/A28_s1','runs/A28_s2']}
def chunks(x8,ids,out,size=1000):
 rows=[]
 for s in range(0,len(ids),size):rows+=measure_array(roundtrip(x8[s:s+size]),ids[s:s+size]);print(out.name if hasattr(out,'name') else out,s+size,flush=True)
 write_csv(out,rows)
if __name__=='__main__':
 what=sys.argv[1]
 if what=='real-gen_val':
  req=read_csv(SETS/'gen_val/requests.csv');chunks(np.load(SETS/'gen_val/real8.npy'),[r['request_id'] for r in req],OUT/'gen_val/real/real.csv')
 elif what=='real-gen_train':
  allr=read_csv(D/'data/real.csv');idx=[i for i,r in enumerate(allr) if r['split']=='gen_train'];X=np.load(D/'data/real.npz')['x']
  ids=[allr[i]['record_id'] for i in idx];chunks(X[idx],ids,OUT/'gen_train/real/real.csv')
 elif what=='existing':
  req=read_csv(SETS/'gen_val/requests.csv');ids=[r['request_id'] for r in req]
  for arm,runs in EXISTING.items():
   for j,run in enumerate(runs):
    f=sorted(glob.glob(str(D/run/'eval/generated_n1004_s50_g1.5_step*.npy')));assert len(f)==1,(run,f)
    x=np.load(f[0]).astype('float32');out=OUT/f'gen_val/{arm}/s{j}_k0.csv'
    if out.exists():continue
    write_csv(out,measure_array(x,ids));print(arm,run,'->',out,flush=True)
 else:raise SystemExit(__doc__)
