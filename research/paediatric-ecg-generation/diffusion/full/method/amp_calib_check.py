"""Amplitude calibration on TRAINING requests (gen_train), frozen amplitude model (pod3/runs_star/Bamp_s0).
Generates ~800 gen_train requests (200 per age band, fixed seed) with the population prior, measures them, and
estimates per age band and amplitude: spread of the drawn targets, the model's scatter around its target, its bias,
and the spread of clean real gen_train children. From these: a shrink factor for the drawn target's deviation from the
local median, so that target spread + model scatter = real spread, and a bias offset. gen_val is not used.
  /usr/bin/python3 amp_calib.py  -> amp_calib.json (read by popprior.py when AMP_CAL is on)
"""
import sys,json,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,skeleton as SK
from common import D,OUT,read_csv,num,LABELS
from sample_star import generate
from measure_full import measure_array
AK=['t_v1_mv','r_v1_mv','s_v1_mv','r_v6_mv','s_v6_mv','t_v5_mv'];BANDS=common.BANDS
band=lambda a:next(b for lo,hi,b in BANDS if lo<=a<hi)
rs=lambda v:np.subtract(*np.nanpercentile(v,[75,25]))/1.349   # robust sd
if __name__=='__main__':
 rows=read_csv(D/'data/real.csv');R=SK.real();rng=np.random.default_rng(20261201);req=[]
 for _,_,b in BANDS:
  ix=[i for i,r in enumerate(rows) if r['split']=='gen_train' and band(float(r['age']))==b];ix=rng.choice(ix,min(200,len(ix)),replace=False)
  for i in sorted(ix):r=rows[i];req.append({**{k:r[k] for k in ['record_id','patient_id','age','male']+LABELS},'band':b,'request_id':f'gen_train_cal_{len(req):05d}'})
 out=OUT/'gen_train_cal';out.mkdir(parents=True,exist_ok=True);common.write_csv(out/'requests.csv',req);ids=[r['request_id'] for r in req]
 f=out/'Bamp_rev2_k0.npy'
 if not f.exists():
  t0=time.time();x,meta,_=generate('pod3/runs_star/Bamp_s0',req,k=0,source='population',beat_guidance=1.0);np.save(f,x.astype('float16'));print('generated',len(req),'in',round((time.time()-t0)/60,1),'min',flush=True)
 if not f.with_suffix('.csv').exists():common.write_csv(f.with_suffix('.csv'),measure_array(np.load(f).astype('float32'),ids));print('measured',flush=True)
 # the targets the prior drew for these requests (same seed as generate(..., k=0))
 import popprior as PP;PP.reset();prng=np.random.default_rng(common.TARGET_SEEDS[0]+31);TG=[PP.draw_request(r,prng)[0] for r in req]
 G={r['id']:r for r in read_csv(f.with_suffix('.csv'))};gb=np.array([r['band'] for r in req])
 feats={r['record_id']:r for r in read_csv(D/'data/real_features.csv')}
 cal={'note':'CHECK: same gen_train requests, prior revision 2 WITH calibration applied','bands':[b for *_,b in BANDS],'shrink':{},'bias':{},'detail':{}}
 for q in AK:
  t=np.array([tg[q] for tg in TG]);g=np.array([num(G[i].get('f1_'+q)) for i in ids]);cal['shrink'][q]=[];cal['bias'][q]=[];cal['detail'][q]=[]
  for _,_,b in BANDS:
   s=gb==b;real=np.array([num(feats[r['record_id']].get(q)) for i,r in enumerate(rows) if r['split']=='gen_train' and not R['flag'][i] and band(float(r['age']))==b and feats.get(r['record_id'],{}).get('ok')=='1'])
   e=(g-t)[s];e=e[np.isfinite(e)];st,se,sr,sg=rs(t[s]),rs(e),rs(real),rs(g[s])
   lam=float(np.clip(np.sqrt(max(sr**2-se**2,.25*sr**2))/st,.5,1.2));bias=float(np.median(e))
   cal['shrink'][q].append(lam);cal['bias'][q].append(bias)
   cal['detail'][q].append({'target_sd':st,'model_scatter_sd':se,'real_clean_sd':sr,'generated_sd':sg,'generated_over_real':sg/sr,'real_positive_share':float(np.mean(real>.05)) if q=='t_v1_mv' else None,
    'target_positive_share':float(np.mean(t[s]>.05)) if q=='t_v1_mv' else None,'generated_positive_share':float(np.nanmean(g[s]>.05)) if q=='t_v1_mv' else None})
   d=cal['detail'][q][-1];print(f"{q:8s} {b:6s} target {st:.3f} scatter {se:.3f} real {sr:.3f} gen/real {sg/sr:.2f} -> shrink {lam:.2f} bias {bias:+.3f}"+(f" | T V1 positive real {d['real_positive_share']:.2f} target {d['target_positive_share']:.2f} gen {d['generated_positive_share']:.2f}" if q=='t_v1_mv' else ''))
 (HERE/'amp_calib_check.json').write_text(json.dumps(cal,indent=1))
