"""Overnight fix tuning for model B (protocol_fixes.json). Generates ECGs for one sampling configuration and scores the
five primary measures on one half of gen_val (results/tune_report_split.json). Uses the same measurement functions as
evaluate.py (features.py measurement, ectopy scan, Stage 1 centiles, real-vs-generated classifier, age regressor);
the real-ECG side comes from runs/B/eval/records.csv (identical for every run).

Configurations:
  default : B's usual sampling (pure noise start, targets drawn from Stage 1 profiles), as in evaluate.py
  siminit : start from the VCG simulator ECG for the same request, noised to --t_start, with B's timing targets taken
            from that simulated ECG's imposed targets (axes left unmasked->masked), so rhythm comes from the simulator
            and morphology/realism from B
  python3 tune_eval.py --run runs/B --name C1 --mode siminit --t_start 0.9 --subset tune [--guidance 1.5 --steps 50]
       [--save results/fixes/C1_s20261028.npy]  -> results/fixes/<name>_<run>.json
"""
from pathlib import Path
import argparse,csv,json,sys,warnings
import numpy as np
warnings.filterwarnings('ignore')
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parent/'vcg-simulator'))
import evaluate as E
from train import LABELS
RHY=['pvc','pac','sinus_tachycardia','sinus_bradycardia']
def rhythm(r):
 for k in RHY:
  if r[k]=='1':return k
 return 'sinus'
def sim_item(item):
 i,r=item;from simulate import simulate
 x,m=simulate(age=float(r['age']),male=int(float(r['male'])),rhythm=rhythm(r),seed=20261118+i)
 return x.astype('float32'),m['target']
def generate(a,val):
 import torch;from scipy.signal import resample_poly;from multiprocessing import Pool
 from model import UNet,cond_vector,sample,encode_targets,limb_from_8
 dev='cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu')
 ck=torch.load(ROOT/a.run/'ema.pt',map_location=dev,weights_only=False);cfg=ck['config']
 net=UNet(**cfg.get('arch',{})).to(dev).eval();net.load_state_dict(ck['ema'])
 scale=np.array(json.loads((ROOT/'data/protocol.json').read_text())['lead_rms_mv_gen_train'],'float32')[None,:,None]
 age=np.array([float(r['age']) for r in val],'float32');male=np.array([float(r['male']) for r in val],'float32')
 lab=np.array([[float(r[l]) for l in LABELS] for r in val],'float32');n=len(val)
 if a.mode=='siminit':
  with Pool(8) as p:S=p.map(sim_item,list(enumerate(val)),chunksize=8)
  x8=np.stack([s[0][[0,1,6,7,8,9,10,11]] for s in S]);x8=resample_poly(x8,64,125,axis=-1)[...,:2560]/scale
  tv,tm=encode_targets([s[1] for s in S],cfg['target_stats'])
 else:
  from targets import draw_all
  tv,tm=encode_targets(draw_all(age,male,lab,seed=20261029),cfg['target_stats']) if cfg['arm']=='B' else (None,None)
 out=[];g=torch.Generator(device='cpu').manual_seed(20261028);torch.manual_seed(20261028)
 for s in range(0,n,64):
  b=slice(s,min(n,s+64));nb=b.stop-b.start;T=lambda v:torch.as_tensor(np.asarray(v[b],'float32'),device=dev)
  tvb=None if tv is None else T(tv);tmb=None if tm is None else T(tm)
  cond=cond_vector(T(age),T(male),T(lab),tvb,tmb);drop={k:torch.ones(nb,dtype=torch.bool,device=dev) for k in ['age','sex','labels','targets']}
  unc=cond_vector(T(age),T(male),T(lab),tvb,tmb,drop)
  if a.mode=='siminit':x=sample(net,cond,unc,(nb,8,2560),steps=a.steps,guidance=a.guidance,x_init=T(x8),t_start=a.t_start)
  else:z=torch.randn((nb,8,2560),generator=g).to(dev);x=sample(net,cond,unc,(nb,8,2560),steps=a.steps,guidance=a.guidance,x_init=z,t_start=1.)
  out.append(x.cpu().numpy()*scale)
 x12=limb_from_8(np.concatenate(out));return resample_poly(x12,125,64,axis=-1)[...,:5000].astype('float16').astype('float32')
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='runs/B');ap.add_argument('--name',required=True);ap.add_argument('--mode',default='default',choices=['default','siminit'])
 ap.add_argument('--t_start',type=float,default=1.0);ap.add_argument('--guidance',type=float,default=1.5);ap.add_argument('--steps',type=int,default=50)
 ap.add_argument('--subset',default='tune',choices=['tune','report','all']);ap.add_argument('--save');a=ap.parse_args()
 from multiprocessing import Pool
 rows=list(csv.DictReader((ROOT/'data/real.csv').open()));val=[r for r in rows if r['split']=='gen_val']
 sp=json.loads((ROOT/'results/tune_report_split.json').read_text());keep=set(sp['tune_patients'] if a.subset=='tune' else sp['report_patients'] if a.subset=='report' else sp['tune_patients']+sp['report_patients'])
 idx=[i for i,r in enumerate(val) if r['patient_id'] in keep];vs=[val[i] for i in idx]
 import os
 if os.environ.get('SMOKE')=='1':vs=vs[:40]
 X=generate(a,vs)
 if a.save:np.save(a.save,X.astype('float16'))
 with Pool(8) as p:gf=p.map(E.measure,zip(X,range(len(X))),chunksize=4);ge=p.map(E.ectopy,list(X),chunksize=4)
 rec={r['record_id']:r for r in csv.DictReader((ROOT/'runs/B/eval/records.csv').open())}
 age=np.array([float(r['age']) for r in vs]);male=np.array([float(r['male']) for r in vs])
 def cg(i,k):
  v=E.num(gf[i].get(k));return float(E.centile(E.P,k,age[i],male[i],v)) if gf[i].get('ok')==1 and np.isfinite(v) else np.nan
 C=np.array([[cg(i,k) for k in E.FEATS] for i in range(len(vs))]);nm=np.array([r['normal']=='1' for r in vs])
 res={'name':a.name,'run':a.run,'mode':a.mode,'t_start':a.t_start,'guidance':a.guidance,'steps':a.steps,'subset':a.subset,'n':len(vs)}
 res['age_centile_bias']=float(np.nanmean([abs(np.nanmedian(C[nm,j])-.5) for j in range(len(E.FEATS))]))
 from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
 from sklearn.model_selection import cross_val_predict,StratifiedKFold
 from sklearn.metrics import roc_auc_score
 M=lambda fs:np.array([[E.num(f.get(k)) for k in E.FEATS] for f in fs])
 rf=[{k:rec[r['record_id']].get('real_'+k) for k in E.FEATS}|{'ok':'1' if rec[r['record_id']].get('real_cent_heart_rate_bpm','')!='' or rec[r['record_id']].get('real_heart_rate_bpm','')!='' else '0'} for r in vs]
 okg=[i for i,f in enumerate(gf) if f.get('ok')==1];okr=[i for i,f in enumerate(rf) if f['ok']=='1']
 Xa=np.c_[np.r_[M([rf[i] for i in okr]),M([gf[i] for i in okg])],np.r_[age[okr],age[okg]]];y=np.r_[np.zeros(len(okr)),np.ones(len(okg))]
 p=cross_val_predict(HistGradientBoostingClassifier(max_iter=200,learning_rate=.05),Xa,y,cv=StratifiedKFold(5,shuffle=True,random_state=0),method='predict_proba')[:,1]
 res['real_vs_generated_auroc']=float(roc_auc_score(y,p))
 feats={r['record_id']:E.wrap(dict(r)) for r in csv.DictReader((ROOT/'data/real_features.csv').open())}
 trn=[r for r in rows if r['split']=='gen_train' and str(feats.get(r['record_id'],{}).get('ok'))=='1']
 reg=HistGradientBoostingRegressor(max_iter=300,learning_rate=.05).fit(M([feats[r['record_id']] for r in trn]),np.array([float(r['age']) for r in trn]))
 res['age_mae_years']=float(np.mean(np.abs(reg.predict(M([gf[i] for i in okg]))-age[okg])))
 t=np.array([r['sinus_tachycardia']=='1' for r in vs]);b=np.array([r['sinus_bradycardia']=='1' for r in vs]);hr=C[:,0]
 res['rate_rhythm_adherence']=float((np.mean(hr[t&np.isfinite(hr)]>.98)+np.mean(hr[b&np.isfinite(hr)]<.02))/2)
 okn=[i for i in range(len(vs)) if nm[i] and ge[i].get('ok')];res['false_early_beats_normal']=float(np.mean([(ge[i].get('a_like',0)>0) or (ge[i].get('v_like',0)>0) for i in okn]))
 res['rmssd_median_centile_normal']=float(np.nanmedian(C[nm,E.FEATS.index('rmssd_ms')]))
 for k in ('pac','pvc'):
  ii=[i for i,r in enumerate(vs) if r[k]=='1' and ge[i].get('ok')];res[f'{k}_a_like']=float(np.mean([ge[i]['a_like']>0 for i in ii])) if ii else None;res[f'{k}_v_like']=float(np.mean([ge[i]['v_like']>0 for i in ii])) if ii else None
 out=ROOT/'results/fixes';out.mkdir(parents=True,exist_ok=True);(out/f"{a.name}_{Path(a.run).name}.json").write_text(json.dumps(res,indent=1));print(json.dumps(res))
if __name__=='__main__':main()
