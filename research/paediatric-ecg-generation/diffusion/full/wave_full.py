"""Waveform-level real-vs-generated AUROC (protocol secondary_measures; cross-fitted, no tuning).

For each generated table: a fixed 1D CNN learns real (round trip) vs generated from raw 12-lead waveforms
(decimated 500 -> 250 Hz, per-lead centred, divided by the real training folds' per-lead SD), 5-fold cross-fitted
by patient with the same folds as metrics_full.request_info. Each record gets an out-of-fold probability; the
measure is the AUROC on (bootstrap-resampled) records. 0.5 = indistinguishable. Fixed: architecture below,
Adam lr 1e-3, 6 epochs, batch 64, torch seed 0 per fold. Nothing is tuned.

  from wave_full import crossfit_wave; pr, pg = crossfit_wave(x_real, x_gen, I)
"""
import numpy as np
from scipy.signal import resample_poly
from sklearn.metrics import roc_auc_score
from metrics_full import N_FOLDS
EPOCHS=6;BATCH=64;LR=1e-3
def _net():
 import torch.nn as nn;layers=[];c=12
 for w,k in ((32,15),(64,9),(96,7),(128,5),(128,5)):layers+=[nn.Conv1d(c,w,k,stride=2,padding=k//2),nn.GroupNorm(8,w),nn.GELU()];c=w
 return nn.Sequential(*layers,nn.AdaptiveAvgPool1d(1),nn.Flatten(),nn.Linear(c,1))
def _prep(x):return resample_poly(np.asarray(x,'float32'),1,2,axis=-1).astype('float32')
def crossfit_wave(xr,xg,I,device=None,log=None):
 import torch
 device=device or ('cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu'))
 xr,xg=_prep(xr),_prep(xg);xr-=xr.mean(-1,keepdims=True);xg-=xg.mean(-1,keepdims=True);pr,pg=np.full(len(xr),np.nan),np.full(len(xg),np.nan)
 for f in range(N_FOLDS):
  tr,te=I['fold']!=f,I['fold']==f;sd=xr[tr].std((0,2),keepdims=True)[0]
  X=np.concatenate([xr[tr],xg[tr]])/sd;y=np.r_[np.zeros(tr.sum()),np.ones(tr.sum())].astype('float32')
  torch.manual_seed(0);net=_net().to(device);opt=torch.optim.Adam(net.parameters(),lr=LR);lossf=torch.nn.BCEWithLogitsLoss();g=np.random.default_rng(f)
  net.train()
  for ep in range(EPOCHS):
   order=g.permutation(len(X))
   for s in range(0,len(X),BATCH):
    b=order[s:s+BATCH];xb=torch.from_numpy(X[b]).to(device);yb=torch.from_numpy(y[b]).to(device)
    opt.zero_grad();loss=lossf(net(xb).squeeze(1),yb);loss.backward();opt.step()
  net.eval()
  with torch.no_grad():
   for src,arr,out in ((0,xr,pr),(1,xg,pg)):
    z=arr[te]/sd;p=np.concatenate([torch.sigmoid(net(torch.from_numpy(z[s:s+256]).to(device))).squeeze(1).cpu().numpy() for s in range(0,len(z),256)]);out[te]=p
  if log:log(f'wave fold {f+1}/{N_FOLDS} done')
 return pr,pg
def wave_auroc(G,R,I,idx):
 pr,pg=G['wave_real'][idx],G['wave_gen'][idx];return float(roc_auc_score(np.r_[np.zeros(len(pr)),np.ones(len(pg))],np.r_[pr,pg]))
