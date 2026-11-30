"""Exploratory (development data): is the PVC result different under the old and new prior settings, or is it noise?
Amplitude model (pod3), the 50 gen_val PVC requests x 3 samples, beat guidance 1.0, both prior settings.
  /usr/bin/python3 test_pvc_prior.py"""
import sys,numpy as np
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,popprior as PP
from common import SETS,read_csv,num
from sample_star import generate
from measure_full import measure_array
if __name__=='__main__':
 req=[r for r in read_csv(SETS/'gen_val/requests.csv') if r['pvc']=='1']
 for name,st in (('old prior',dict(FIT_CLEAN_ONLY=False,RMSSD_SOURCE='features',DEFAULT_MODE='gauss',clip=1.6,clip_sa=1.6)),('new prior',dict(FIT_CLEAN_ONLY=True,RMSSD_SOURCE='skeleton',DEFAULT_MODE='copula',clip=1.3,clip_sa=2.0))):
  for k,v in st.items():
   if k in ('FIT_CLEAN_ONLY','RMSSD_SOURCE','DEFAULT_MODE'):setattr(PP,k,v)
   else:PP.RHYTHM[k]=v
  PP.reset();V=[];P=[];Q=[]
  for k in (0,1,2):
   x,_,_=generate('pod3/runs_star/Bamp_s0',req,k=k,source='population',beat_guidance=1.0);rows=measure_array(x,[r['request_id'] for r in req]);c=lambda q:np.array([num(r.get(q)) for r in rows])
   V+=list(c('ect_v_like')>0);P+=list(c('ect_premature')>0);Q+=list(c('f1_qrs_ms'))
  n=len(V);p=np.mean(V);print(f"{name}: {n} PVC requests | confirmed wide premature beat {p:.2f} (+-{1.96*np.sqrt(p*(1-p)/n):.2f}) | any premature {np.mean(P):.2f} | median normal QRS {np.nanmedian(Q):.0f} ms",flush=True)
