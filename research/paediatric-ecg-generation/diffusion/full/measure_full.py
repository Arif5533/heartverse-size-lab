"""Measure a set of 12-lead ECGs (n, 12, 5000 mV at 500 Hz) with two independent delineators plus the ectopy scan.

  1. features.py (Stage 1; global QRS from spatial velocity, tangent T end, knee P) -> the 18 FEATS and more;
  2. an independent delineator: neurokit2 0.2.10 ecg_delineate(method='dwt') on lead II (after the same Stage 1
     clean), per-beat fiducials -> median HR, PR, P, QRS, QT (columns d2_*). It shares no code with features.py's
     boundary logic;
  3. evaluate.ectopy (premature-beat scan), unchanged.
Failures are kept as rows with ok = 0 and an error text; they are counted per arm, never silently dropped.

  /usr/bin/python3 measure_full.py <signals.npy> <ids.csv|-> <out.csv>
  from measure_full import measure_array; rows = measure_array(x, ids)
"""
import sys,warnings
import numpy as np
from multiprocessing import Pool
warnings.filterwarnings('ignore')
import common
import features as F
import neurokit2 as nk
from evaluate import measure as m1,ectopy   # diffusion/evaluate.py (unchanged): features.py measure + axis wrap, ectopy scan
FS=500
def delineate2(x):
 out={}
 try:
  s=F.clean(np.asarray(x[1],float));r=np.asarray(nk.ecg_peaks(s,sampling_rate=FS)[1]['ECG_R_Peaks'])
  assert len(r)>=6,'too few beats'
  _,w=nk.ecg_delineate(s,r,sampling_rate=FS,method='dwt')
  g=lambda k:np.asarray(w.get(k,[np.nan]*len(r)),float)
  pon,poff,ron,roff,toff=g('ECG_P_Onsets'),g('ECG_P_Offsets'),g('ECG_R_Onsets'),g('ECG_R_Offsets'),g('ECG_T_Offsets')
  med=lambda a:float(np.nanmedian(a)*1000/FS) if np.isfinite(a).any() else np.nan
  q=lambda a:np.where((a>0)&(a<FS),a,np.nan)  # a duration must be positive and under 1 s, else the fiducials were mis-paired
  out={'d2_heart_rate_bpm':float(60*FS/np.median(np.diff(r))),'d2_pr_ms':med(q(ron-pon)),'d2_p_ms':med(q(poff-pon)),'d2_qrs_ms':med(q(roff-ron)),'d2_qt_ms':med(q(toff-ron)),
   'd2_beats':int(len(r)),'d2_ok':1}
 except Exception as e:out={'d2_ok':0,'d2_error':f'{type(e).__name__}: {e}'[:200]}
 return out
def _one(item):
 x,i=item;x=np.asarray(x,'float32');a=m1((x,i));a={'f1_'+k:v for k,v in a.items() if k!='record_id'}
 e=ectopy(x);e={'ect_'+k:v for k,v in e.items()}
 return {**a,**delineate2(x),**e}
def measure_array(x,ids,procs=8):
 with Pool(procs) as p:res=p.map(_one,zip(list(x),range(len(x))),chunksize=4)
 return [{'id':i,**r} for i,r in zip(ids,res)]
if __name__=='__main__':
 x=np.load(sys.argv[1],mmap_mode='r');ids=[r['request_id'] for r in common.read_csv(sys.argv[2])] if sys.argv[2]!='-' else [str(i) for i in range(len(x))]
 rows=measure_array(np.asarray(x,'float32'),ids);common.write_csv(sys.argv[3],rows)
 print(sys.argv[3],'measured',len(rows),'features.py ok',sum(r.get('f1_ok')==1 for r in rows),'dwt ok',sum(r.get('d2_ok')==1 for r in rows))
