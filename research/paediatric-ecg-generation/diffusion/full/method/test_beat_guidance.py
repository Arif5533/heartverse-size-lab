"""Exploratory (development data): does beat-type guidance make requested PVC/PAC beats more distinct?
B* (pod1) + population prior, all gen_val requests with a PVC or PAC label, sample 0, beat_guidance 0 / 1 / 2.
  /usr/bin/python3 test_beat_guidance.py"""
import sys,numpy as np
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common
from common import SETS,read_csv,num
from sample_star import generate
from measure_full import measure_array
if __name__=='__main__':
 req=[r for r in read_csv(SETS/'gen_val/requests.csv') if r['pvc']=='1' or r['pac']=='1'];pv=np.array([r['pvc']=='1' for r in req]);pa=~pv
 print('requests: PVC',int(pv.sum()),'PAC only',int(pa.sum()),'| reference: the detector confirms 64% of real marked PVC beats as wide-premature')
 for g in (0.,1.,2.):
  x,_,_=generate('pod1/runs_star/B_s0',req,k=0,source='population',beat_guidance=g);rows=measure_array(x,[r['request_id'] for r in req]);c=lambda k:np.array([num(r.get(k)) for r in rows])
  v,a,p=c('ect_v_like'),c('ect_a_like'),c('ect_premature')
  print(f"beat guidance {g}: PVC requests wide-premature {np.mean(v[pv]>0):.2f}, any premature {np.mean(p[pv]>0):.2f} | PAC requests narrow-premature {np.mean(a[pa]>0):.2f}, wrongly wide {np.mean(v[pa]>0):.2f} | median QRS {np.nanmedian(c('f1_qrs_ms')):.0f} ms, peak>5mV {np.mean(np.abs(x).max((1,2))>5):.2f}, measured ok {np.mean(c('f1_ok')==1):.2f}",flush=True)
