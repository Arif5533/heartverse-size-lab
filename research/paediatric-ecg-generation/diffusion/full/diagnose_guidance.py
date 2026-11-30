"""Exploratory (development data only): does classifier-free guidance narrow B's variety?
B (runs/B) and A28 (runs/A28_s20261028) on all gen_val requests at guidance 1.0 (no guidance) and 1.5 (locked
setting), one sample each (noise seed 20261128, profile targets seed 20261029). Reports the embedding FD per
age band, its spread (trace of covariance) vs real, and PRDC. Not part of the registered analysis.
  /usr/bin/python3 diagnose_guidance.py
"""
import json
import numpy as np
import torch
import common,fd_full as F,metrics_full as M
from common import D,OUT,SETS,read_csv,roundtrip
from sample import Generator
from targets_full import profile_targets
from model import encode_targets
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'))
 Er=pca(F.embed_ptbxl(roundtrip(np.load(SETS/'gen_val/real8.npy'))))
 age=np.array([float(r['age']) for r in req]);male=np.array([float(r['male']) for r in req]);lab=common.label_matrix(req);out={};cache=OUT/'gen_val_diag';cache.mkdir(exist_ok=True)
 for arm,run in (('B','runs/B'),('A28','runs/A28_s20261028')):
  g=Generator(run);tv=tm=None
  if arm=='B':tv,tm=encode_targets(profile_targets(req,0),g.cfg['target_stats'])
  for gw in (1.0,1.5):
   f=cache/f'{arm}_g{gw}.npy'
   if f.exists():x=np.load(f).astype('float32')
   else:x=g.generate(age,male,lab,tv,tm,seed=20261128,steps=50,guidance=gw);np.save(f,x.astype('float16'));x=x.astype('float16').astype('float32')
   Eg=pca(F.embed_ptbxl(x));pr=F.prdc_indicators(Eg,Er,I);row={'fd_mean_over_bands':F.age_fd(Eg,Er,I,np.arange(len(req)))}
   for _,_,b in common.BANDS:
    ib=np.where(I['band']==b)[0];row[b]={'fd':F.frechet(Eg[ib],Er[ib]),'spread_gen':float(np.trace(np.cov(Eg[ib],rowvar=False))),'spread_real':float(np.trace(np.cov(Er[ib],rowvar=False))),
     'recall':float(np.nanmean(pr['recall'][ib])),'precision':float(np.nanmean(pr['precision'][ib]))}
   out[f'{arm}_g{gw}']=row;print(arm,'guidance',gw,'FD',round(row['fd_mean_over_bands'],2),{b:(round(row[b]['fd'],1),round(row[b]['spread_gen'],1),round(row[b]['recall'],2)) for _,_,b in common.BANDS},flush=True)
 (OUT/'gen_val/diagnose_guidance.json').write_text(json.dumps(out,indent=1))
