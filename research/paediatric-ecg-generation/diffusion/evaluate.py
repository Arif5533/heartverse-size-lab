"""Evaluate a generator arm on the gen_val conditions (identical procedure for arms A and B).

For every gen_val record, one ECG is generated with the same age, sex and labels, and both are measured with the
Stage 1 pipeline. Reported:
  1. age fidelity of 'normal' requests against Stage 1 centiles (inside p2-p98, median centile by age band);
  2. real-vs-generated discrimination on measured features + age (5-fold AUROC; 0.5 = indistinguishable);
  3. age recovery: regressor trained on real gen_train features, MAE on real gen_val vs generated;
  4. rhythm adherence without beat labels: an ectopy scan (premature beats, width relative to the ECG's own beats)
     applied identically to real gen_val records and to generated ones, plus heart rate for tachy/bradycardia;
  5. memorisation: nearest gen_train neighbour distance in standardised feature space, generated vs real gen_val.

  python3 evaluate.py runs/A [--n 1004] [--guidance 1.5]   -> runs/A/eval/
"""
from pathlib import Path
import argparse,csv,json,sys,warnings
import numpy as np
from multiprocessing import Pool
warnings.filterwarnings('ignore')
ROOT=Path(__file__).resolve().parent;S1=ROOT.parent/'age-profiles';sys.path.insert(0,str(S1))
import features as F
from profiles import centile
import neurokit2 as nk
from train import LABELS
P=json.loads((S1/'results/age_profiles.json').read_text())
FEATS=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms','qtc_bazett_ms','qrs_axis_wrapped_deg','p_axis_deg','t_axis_deg','r_v1_mv','s_v1_mv','r_v5_mv','r_v6_mv','s_v6_mv','t_v1_mv','t_v5_mv','rs_ratio_v1','rmssd_ms']
BANDS=[(1,3),(3,6),(6,10),(10,15)]
def num(v):
 try:return float(v)
 except (TypeError,ValueError):return np.nan
def wrap(f):a=num(f.get('qrs_axis_deg'));f['qrs_axis_wrapped_deg']=a+360 if a<-90 else a;return f
def measure(item):x,i=item;return wrap(F.measure({'record_id':f'g{i}','signal':x.astype(float)})[0])
def ectopy(x):
 """Annotation-free scan: per detected beat, prematurity (RR before / median RR) and single-beat QRS width relative
 to the median width of this ECG's non-premature beats. V-like: premature (<0.85) and ratio >= 1.25; A-like:
 premature and ratio <= 1.15."""
 try:
  cl=np.stack([F.clean(s) for s in x]);lead=max((1,0,10),key=lambda j:np.ptp(cl[j]));pk=np.asarray(nk.ecg_peaks(cl[lead],sampling_rate=500)[1]['ECG_R_Peaks'])
  if len(pk)<5:return {'ok':0}
  rr=np.diff(pk);med=np.median(rr);W=[]
  for j,p in enumerate(pk):
   pre=min(F.PRE,int(.45*(rr[j-1] if j>0 else med)),p);post=min(F.POST,int(med),cl.shape[1]-p)
   if pre<40 or post<60:W.append(np.nan);continue
   w=np.full((12,F.PRE+F.POST),np.nan);w[:,F.PRE-pre:F.PRE+post]=cl[:,p-pre:p+post];qon,qoff=F.qrs_bounds(w,pre,post);W.append(F.ms(qoff-qon))
  W=np.array(W);prem=np.r_[np.nan,rr/med];normal=~(prem<.85)&np.isfinite(W);ref=np.median(W[normal]) if normal.any() else np.nan;ratio=W/ref
  return {'ok':1,'v_like':int(np.nansum((prem<.85)&(ratio>=1.25))),'a_like':int(np.nansum((prem<.85)&(ratio<=1.15))),'premature':int(np.nansum(prem<.85))}
 except Exception:return {'ok':0}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('run');ap.add_argument('--n',type=int,default=0);ap.add_argument('--guidance',type=float,default=1.5);ap.add_argument('--steps',type=int,default=50);a=ap.parse_args()
 from sample import Generator
 out=ROOT/a.run/'eval';out.mkdir(exist_ok=True);rows=list(csv.DictReader((ROOT/'data/real.csv').open()))
 feats={r['record_id']:wrap(dict(r)) for r in csv.DictReader((ROOT/'data/real_features.csv').open())}
 val=[r for r in rows if r['split']=='gen_val'];val=val[:a.n] if a.n else val;train=[r for r in rows if r['split']=='gen_train']
 g=Generator(a.run);lab=np.array([[float(r[l]) for l in LABELS] for r in val]);age=np.array([float(r['age']) for r in val]);male=np.array([float(r['male']) for r in val])
 tv=tm=None
 if g.cfg['arm']=='B':  # targets drawn from Stage 1 profiles for each requested age/sex/rhythm, not from the gen_val record
  from targets import draw_all
  from model import encode_targets
  tv,tm=encode_targets(draw_all(age,male,lab,seed=20261029),g.cfg['target_stats'])
 cache=out/f'generated_n{len(val)}_s{a.steps}_g{a.guidance}_step{g.step}.npy'
 if cache.exists():x=np.load(cache).astype('float32')
 else:x=g.generate(age,male,lab,tv,tm,seed=20261028,steps=a.steps,guidance=a.guidance);np.save(cache,x.astype('float16'));x=x.astype('float16').astype('float32')  # measure exactly what is cached, so first runs and re-runs agree
 with Pool(8) as p:gf=p.map(measure,zip(x,range(len(x))),chunksize=4);ge=p.map(ectopy,list(x),chunksize=4)
 import wfdb
 def real_signal(r):return F.load(r['path'])
 with Pool(8) as p:re=p.map(ectopy,[real_signal(r) for r in val],chunksize=4)
 rf=[feats.get(r['record_id'],{'ok':'0'}) for r in val];res={'run':a.run,'step':g.step,'guidance':a.guidance,'sampling_steps':a.steps,'n':len(val),'measured_generated':int(sum(f.get('ok')==1 for f in gf))}
 # 1. Age fidelity of normal requests
 isn=[i for i,r in enumerate(val) if r['normal']=='1']
 def cents(fs,idx,k):return np.array([centile(P,k,age[i],male[i],num(fs[i].get(k))) for i in idx if str(fs[i].get('ok'))=='1' and np.isfinite(num(fs[i].get(k)))])
 res['normal_requests']={'n':len(isn)}
 for k in FEATS:
  cg,cr=cents(gf,isn,k),cents(rf,isn,k)
  res['normal_requests'][k]={'generated_inside_p2_p98':float(((cg>=.02)&(cg<=.98)).mean()) if len(cg) else None,'generated_median_centile':float(np.median(cg)) if len(cg) else None,
   'real_inside_p2_p98':float(((cr>=.02)&(cr<=.98)).mean()) if len(cr) else None,'real_median_centile':float(np.median(cr)) if len(cr) else None}
 # 2-3. Discrimination and age recovery on measured features
 from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
 from sklearn.model_selection import cross_val_predict,StratifiedKFold
 from sklearn.metrics import roc_auc_score,mean_absolute_error
 M=lambda fs:np.array([[num(f.get(k)) for k in FEATS] for f in fs])
 okg=[i for i,f in enumerate(gf) if f.get('ok')==1];okr=[i for i,f in enumerate(rf) if str(f.get('ok'))=='1']
 X=np.r_[M([rf[i] for i in okr]),M([gf[i] for i in okg])];y=np.r_[np.zeros(len(okr)),np.ones(len(okg))];Xa=np.c_[X,np.r_[age[okr],age[okg]]]
 p=cross_val_predict(HistGradientBoostingClassifier(max_iter=200,learning_rate=.05),Xa,y,cv=StratifiedKFold(5,shuffle=True,random_state=0),method='predict_proba')[:,1]
 res['real_vs_generated_auroc']=float(roc_auc_score(y,p))
 rvgr={i:float(p[j]) for j,i in enumerate(okr)};rvgg={i:float(p[len(okr)+j]) for j,i in enumerate(okg)}
 trn=[r for r in train if str(feats.get(r['record_id'],{}).get('ok'))=='1'];tf=[feats[r['record_id']] for r in trn];Xt=M(tf);at=np.array([float(r['age']) for r in trn])
 reg=HistGradientBoostingRegressor(max_iter=300,learning_rate=.05).fit(Xt,at)
 apr=dict(zip(okr,reg.predict(M([rf[i] for i in okr])).tolist()));apg=dict(zip(okg,reg.predict(M([gf[i] for i in okg])).tolist()))
 res['age_recovery_mae_years']={'real_gen_val':float(mean_absolute_error(age[okr],reg.predict(M([rf[i] for i in okr])))),'generated':float(mean_absolute_error(age[okg],reg.predict(M([gf[i] for i in okg]))))}
 # 4. Rhythm adherence
 def rate(es,idx,key):v=[es[i][key]>0 for i in idx if es[i].get('ok')];return float(np.mean(v)) if v else None
 rh={}
 for l in ['normal','pac','pvc','sinus_tachycardia','sinus_bradycardia']:
  idx=[i for i,r in enumerate(val) if r[l]=='1']
  d={'n':len(idx)}
  for src,es in [('real',re),('generated',ge)]:d[f'{src}_v_like']=rate(es,idx,'v_like');d[f'{src}_a_like']=rate(es,idx,'a_like')
  if 'cardia' in l or l=='normal':
   for src,fs in [('real',rf),('generated',gf)]:
    hr=np.array([num(fs[i].get('heart_rate_bpm')) for i in idx]);c=cents(fs,idx,'heart_rate_bpm')
    d[f'{src}_median_hr']=float(np.nanmedian(hr)) if len(hr) else None;d[f'{src}_hr_above_age_p98']=float((c>.98).mean()) if len(c) else None;d[f'{src}_hr_below_age_p2']=float((c<.02).mean()) if len(c) else None
  rh[l]=d
 res['rhythm']=rh
 # 5. Memorisation: nearest gen_train neighbour in standardised feature space
 mu,sd=np.nanmean(Xt,0),np.nanstd(Xt,0);Z=lambda A:np.nan_to_num((A-mu)/sd)
 Zt=Z(Xt);nn=lambda A:np.array([np.sqrt(((Zt-v)**2).sum(1)).min() for v in Z(A)])
 dr,dg=nn(M([rf[i] for i in okr])),nn(M([gf[i] for i in okg]))
 res['nearest_train_neighbour_distance']={'real_gen_val_median':float(np.median(dr)),'generated_median':float(np.median(dg)),'generated_below_real_p5':float((dg<np.percentile(dr,5)).mean())}
 # Per-record results (added Nov 17, 2026) so differences can get patient-bootstrap intervals; metrics above are unchanged.
 dgi={i:float(d) for i,d in zip(okg,dg)};dri={i:float(d) for i,d in zip(okr,dr)}
 def cval(fs,i,k):
  v=num(fs[i].get(k));return float(centile(P,k,age[i],male[i],v)) if str(fs[i].get('ok'))=='1' and np.isfinite(v) else ''
 cols=['record_id','patient_id','age','male']+LABELS+[f'{s}_{k}' for s in ('gen','real') for k in FEATS]+[f'{s}_cent_{k}' for s in ('gen','real') for k in FEATS]+[f'{s}_{e}' for s in ('gen','real') for e in ('ok','v_like','a_like','premature')]+['gen_nn_dist','real_nn_dist','gen_rvg_prob','real_rvg_prob','gen_age_pred','real_age_pred']
 with (out/'records.csv').open('w',newline='') as fh:
  w=csv.writer(fh);w.writerow(cols)
  for i,r in enumerate(val):
   row=[r['record_id'],r['patient_id'],r['age'],r['male']]+[r[l] for l in LABELS]
   row+=[(num(fs[i].get(k)) if str(fs[i].get('ok'))=='1' else '') for fs in (gf,rf) for k in FEATS]
   row+=[cval(fs,i,k) for fs in (gf,rf) for k in FEATS]
   row+=[es[i].get(e,'') for es in (ge,re) for e in ('ok','v_like','a_like','premature')]
   row+=[dgi.get(i,''),dri.get(i,''),rvgg.get(i,''),rvgr.get(i,''),apg.get(i,''),apr.get(i,'')];w.writerow(row)
 (out/'metrics.json').write_text(json.dumps(res,indent=1));print(json.dumps({k:v for k,v in res.items() if k!='normal_requests'},indent=1))
 print('normal requests:',{k:(v['generated_inside_p2_p98'],v['generated_median_centile']) for k,v in res['normal_requests'].items() if k!='n'})
if __name__=='__main__':main()
