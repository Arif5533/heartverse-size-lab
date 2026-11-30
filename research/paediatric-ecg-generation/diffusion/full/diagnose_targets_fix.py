"""Exploratory (development data): does B lose variety because normal-child targets are imposed on every request?
runs/B, all gen_val requests, sample 0, three ways of choosing targets:
  profile        Stage 1 normal-child profile targets for every request (current B)
  profile_normal profile targets only for requests WITHOUT 'other findings'; no targets otherwise
  donor          targets measured on a real gen_train child of the same age band, sex and labels
Reports FD, spread and PRDC in the ptbxl_cnn embedding, overall and by label group.
  /usr/bin/python3 diagnose_targets_fix.py -> out/gen_val/diagnose_targets_fix.json
"""
import json
import numpy as np
import common,fd_full as F,metrics_full as M
from common import OUT,SETS,read_csv,roundtrip
from generate_full import network
from targets_full import profile_targets,donor_targets
from model import TARGETS
def prdc(Eg,Er,k=5):
 d=np.sqrt(((Eg[:,None]-Er[None])**2).sum(-1));rr=np.sort(np.sqrt(((Er[:,None]-Er[None])**2).sum(-1)),1)[:,k];rg=np.sort(np.sqrt(((Eg[:,None]-Eg[None])**2).sum(-1)),1)[:,k]
 return float((d<rr[None]).any(1).mean()),float((d.T<rg[None]).any(1).mean())
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'))
 Er=pca(F.embed_ptbxl(roundtrip(np.load(SETS/'gen_val/real8.npy'))))
 prof=profile_targets(req,0);nan={k:float('nan') for k in TARGETS}
 variants={'profile':prof,'profile_normal':[t if r['other_findings']!='1' else nan for r,t in zip(req,prof)],'donor':donor_targets(req,0)[0]}
 groups={'all':np.ones(len(req),bool),'normal label':I['normal'],'other findings':I['other_findings']&~I['normal']};out={}
 cache=OUT/'gen_val_diag';cache.mkdir(exist_ok=True)
 for name,tg in variants.items():
  f=cache/f'Bfixtest_{name}.npy'
  if f.exists():x=np.load(f).astype('float32')
  else:x,_=network('runs/B',req,0,'default',tg);np.save(f,x.astype('float16'))
  Eg=pca(F.embed_ptbxl(x));out[name]={}
  for g,m in groups.items():
   p,r=prdc(Eg[m],Er[m]);out[name][g]={'fd':F.frechet(Eg[m],Er[m]),'spread_ratio':float(np.trace(np.cov(Eg[m],rowvar=False))/np.trace(np.cov(Er[m],rowvar=False))),'precision':p,'recall':r}
   print(f"{name:15s} {g:15s} FD {out[name][g]['fd']:6.2f}  spread/real {out[name][g]['spread_ratio']:.2f}  precision {p:.3f}  recall {r:.3f}",flush=True)
 (OUT/'gen_val/diagnose_targets_fix.json').write_text(json.dumps(out,indent=1))
