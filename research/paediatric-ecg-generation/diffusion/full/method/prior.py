"""Developmental prior densities for prior-likelihood guidance (method development).

For each request (age, sex, rhythm labels) the Stage 1 developmental model (targets.draw: copula over age-band
feature quantiles, toddler heart-rate override, tachy/brady rules) is sampled M times; the draws are encoded like
B's targets (model.encode_targets: normalised logs, axes as sin/cos) and summarised as a Gaussian (mean, Cholesky
of covariance + ridge). This is the prior p(features | age, sex, rhythm) that guidance pulls generated ECGs toward,
as a *region* (density), not a point.

  from prior import request_priors; mu, L = request_priors(req, M=256)   # (n, 11), (n, 11, 11)
"""
import sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import common
from model import encode_targets
from proxy import stats
def request_priors(req,M=256,seed=20261201,ridge=1e-2):
 from targets import draw
 rng=np.random.default_rng(seed);st=stats();n=len(req);mu=np.zeros((n,11),'float32');L=np.zeros((n,11,11),'float32')
 cache={}
 for i,r in enumerate(req):
  key=(round(float(r['age']),1),r['male'],tuple(r[l] for l in common.LABELS))
  if key not in cache:
   lab=np.array([float(r[l]) for l in common.LABELS]);v,_=encode_targets([draw(float(r['age']),float(r['male']),lab,rng) for _ in range(M)],st)
   C=np.cov(v,rowvar=False)+ridge*np.eye(11);cache[key]=(v.mean(0),np.linalg.cholesky(C))
  mu[i],L[i]=cache[key]
 return mu,L
if __name__=='__main__':
 import time;req=common.read_csv(common.SETS/'gen_val/requests.csv')[:64];t=time.time();mu,L=request_priors(req,M=256)
 print('64 requests in',round(time.time()-t,1),'s; mean of means',mu.mean(0).round(2),'mean sd',np.sqrt((L@L.transpose(0,2,1)).diagonal(axis1=1,axis2=2)).mean(0).round(2))
