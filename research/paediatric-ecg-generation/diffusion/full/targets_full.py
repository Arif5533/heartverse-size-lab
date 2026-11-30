"""Generation targets for a request set: Stage 1 profile draws (arm B, as before) and real-donor draws (arm B_donor).

B_donor (protocol arms.B_donor): for each request, the 8 targets are the features.py measurements of one real
gen_train ECG drawn at random from the same age band, sex and exact label set; if none exists, from the same
age band and sex. No Stage 1 modelling and no toddler override. Donor values are the same raw-file measurements
B was trained on (data/real_features.csv). Missing donor values stay missing (masked), as in training.

  from targets_full import profile_targets, donor_targets
  rows = profile_targets(requests, k)    # list of dicts over model.TARGETS, sample k in 0..2
  rows, info = donor_targets(requests, k)
"""
import numpy as np
from common import D,LABELS,TARGET_SEEDS,DONOR_SEEDS,band,read_csv,num
from model import TARGETS
_POOL=None
def _pool():
 global _POOL
 if _POOL is None:
  feats={r['record_id']:r for r in read_csv(D/'data/real_features.csv')}
  rows=[r for r in read_csv(D/'data/real.csv') if r['split']=='gen_train' and feats.get(r['record_id'],{}).get('ok')=='1']
  by_full,by_bs={},{}
  for r in rows:
   key=(band(float(r['age'])),r['male'],tuple(r[l] for l in LABELS));by_full.setdefault(key,[]).append(r['record_id']);by_bs.setdefault(key[:2],[]).append(r['record_id'])
  _POOL=(feats,by_full,by_bs)
 return _POOL
def profile_targets(req,k):
 from targets import draw_all   # diffusion/targets.py, unchanged
 age=np.array([float(r['age']) for r in req]);male=np.array([float(r['male']) for r in req]);lab=np.array([[float(r[l]) for l in LABELS] for r in req])
 return draw_all(age,male,lab,seed=TARGET_SEEDS[k])
def donor_targets(req,k):
 feats,by_full,by_bs=_pool();rng=np.random.default_rng(DONOR_SEEDS[k]);out=[];info={'exact_match':0,'fallback_band_sex':0,'donors':[]}
 for r in req:
  key=(band(float(r['age'])),str(int(float(r['male']))),tuple(str(int(float(r[l]))) for l in LABELS))
  cand=by_full.get(key)
  if cand:info['exact_match']+=1
  else:cand=by_bs[key[:2]];info['fallback_band_sex']+=1
  rid=cand[int(rng.integers(len(cand)))];f=feats[rid];info['donors'].append(rid)
  out.append({t:num(f.get(t)) for t in TARGETS})
 return out,info
if __name__=='__main__':
 req=read_csv(__import__('common').SETS/'gen_val/requests.csv')
 p=profile_targets(req,0);d,info=donor_targets(req,0)
 print('profile example',{k:round(v,1) for k,v in p[0].items()});print('donor example',{k:round(v,1) for k,v in d[0].items()})
 print('donor matching',{k:v for k,v in info.items() if k!='donors'},'distinct donors',len(set(info['donors'])))
 for t in ('heart_rate_bpm','qt_ms','qrs_axis_deg'):
  a=np.array([x[t] for x in p]);b=np.array([x[t] for x in d]);print(t,'profile median',round(np.nanmedian(a),1),'donor median',round(np.nanmedian(b),1),'donor missing',int(np.isnan(b).sum()))
