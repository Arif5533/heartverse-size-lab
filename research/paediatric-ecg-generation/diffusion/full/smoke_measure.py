"""Smoke test (development data only): both delineators on N round-trip gen_val ECGs, plus agreement summary.
  /usr/bin/python3 smoke_measure.py [N]"""
import sys,time
import numpy as np
import common
from measure_full import measure_array
if __name__=='__main__':
 n=int(sys.argv[1]) if len(sys.argv)>1 else 40
 x8=np.load(common.SETS/'gen_val/real8.npy')[:n];req=common.read_csv(common.SETS/'gen_val/requests.csv')[:n]
 t=time.time();rows=measure_array(common.roundtrip(x8),[r['request_id'] for r in req]);print(n,'ECGs in',round(time.time()-t,1),'s')
 print('features.py ok',sum(r.get('f1_ok')==1 for r in rows),'| dwt ok',sum(r.get('d2_ok')==1 for r in rows),'| ectopy ok',sum(r.get('ect_ok')==1 for r in rows))
 for k in ('heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms'):
  a=np.array([common.num(r.get('f1_'+k)) for r in rows]);b=np.array([common.num(r.get('d2_'+k)) for r in rows]);m=np.isfinite(a)&np.isfinite(b)
  print(f'{k:16s} features.py median {np.nanmedian(a):6.1f} | dwt median {np.nanmedian(b):6.1f} | mean dwt-f1 {np.mean(b[m]-a[m]):6.1f} | sd {np.std(b[m]-a[m]):5.1f} | both n={m.sum()}')
 errs=[r.get('d2_error') for r in rows if r.get('d2_ok')!=1]
 if errs:print('dwt errors:',errs[:3])
