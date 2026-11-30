"""Per-record quantities and measures for the full study (protocol: primary_endpoint, secondary_measures).

Layout (out/<set>/): real/real.csv (round-trip real reference, one row per request), <arm>/s<j>_k<k>.csv
(training seed j, generated sample k; rows aligned with sets/<set>/requests.csv). Embedding-based measures
(primary Fréchet distance, PRDC) and the waveform AUROC live in fd_full.py / wave_full.py and plug into the
same bootstrap through 'extra' per-record arrays.

Every measure function has the form  m(G, R, idx) -> float, where G is one generated table, R the real table,
and idx are request indices (they may repeat: patient bootstrap). Lower is better unless noted in DIRECTION.
"""
import numpy as np
from scipy.stats import wasserstein_distance,ks_2samp
from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
from sklearn.metrics import roc_auc_score
import common
from common import FEATS,LABELS,SITE_INVARIANT,num,read_csv
from profiles import centile
P=common.json.loads((common.S1/'results/age_profiles.json').read_text())
D2=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms']
CV_SEED=20261129;N_FOLDS=5
def wrap_axis(v):return v+360 if v<-90 else v
def table(rows,req,cent=True):
 """Measured rows (measure_full.py output) aligned to requests -> dict of arrays."""
 by={r['id']:r for r in rows};T={'n':len(req)}
 for src,keys in (('f1',FEATS),('d2',D2)):
  ok=np.array([num(by[q['request_id']].get(f'{src}_ok'))==1 for q in req])
  for k in keys:
   v=np.array([num(by[q['request_id']].get(f'{src}_{k}')) for q in req]);T[f'{src}_{k}']=np.where(ok,v,np.nan)
  T[f'{src}_ok']=ok
 T['ect_ok']=np.array([num(by[q['request_id']].get('ect_ok'))==1 for q in req])
 T['early']=np.array([(num(by[q['request_id']].get('ect_a_like'))>0) or (num(by[q['request_id']].get('ect_v_like'))>0) for q in req])
 age=np.array([float(q['age']) for q in req]);male=np.array([float(q['male']) for q in req])
 if cent:T['cent']=np.array([[centile(P,k,a,m,v) if np.isfinite(v) else np.nan for k in FEATS for v in [T['f1_'+k][i]]] for i,(a,m) in enumerate(zip(age,male))])
 return T
def request_info(req):
 I={'age':np.array([float(q['age']) for q in req]),'male':np.array([float(q['male']) for q in req]),'patient':np.array([q['patient_id'] for q in req]),
  'band':np.array([q['band'] for q in req])}
 for l in LABELS:I[l]=np.array([q[l]=='1' for q in req])
 rng=np.random.default_rng(CV_SEED);pats=np.unique(I['patient']);fold_of=dict(zip(pats,rng.permutation(len(pats))%N_FOLDS))
 I['fold']=np.array([fold_of[p] for p in I['patient']]);return I
def X(T,I,keys=FEATS,src='f1',with_age=False):
 M=np.stack([T[f'{src}_{k}'] for k in keys],1);return np.c_[M,I['age']] if with_age else M
# ---------- cross-fitted per-record quantities (computed once per generated table) ----------
def crossfit_rvg(G,R,I):
 """Feature-based real-vs-generated classifier, 5-fold cross-fitted by patient -> (real_prob, gen_prob)."""
 Xr,Xg=X(R,I,with_age=True),X(G,I,with_age=True);pr,pg=np.full(len(Xr),np.nan),np.full(len(Xg),np.nan)
 for f in range(N_FOLDS):
  tr,te=I['fold']!=f,I['fold']==f
  okr,okg=tr&R['f1_ok'],tr&G['f1_ok']
  clf=HistGradientBoostingClassifier(max_iter=200,learning_rate=.05,random_state=0).fit(np.r_[Xr[okr],Xg[okg]],np.r_[np.zeros(okr.sum()),np.ones(okg.sum())])
  a,b=te&R['f1_ok'],te&G['f1_ok'];pr[a]=clf.predict_proba(Xr[a])[:,1];pg[b]=clf.predict_proba(Xg[b])[:,1]
 return pr,pg
def crossfit_tstr(G,R,I):
 """Train-on-synthetic, test-on-real age regression, cross-fitted by patient -> absolute error per real record."""
 Xr,Xg=X(R,I),X(G,I);err=np.full(len(Xr),np.nan)
 for f in range(N_FOLDS):
  tr,te=(I['fold']!=f)&G['f1_ok'],(I['fold']==f)&R['f1_ok']
  reg=HistGradientBoostingRegressor(max_iter=300,learning_rate=.05,random_state=0).fit(Xg[tr],I['age'][tr]);err[te]=np.abs(reg.predict(Xr[te])-I['age'][te])
 return err
def age_regressor(train_rows,train_req):
 """Original measure 3: regressor trained on real gen_train round-trip features (fixed; never refit on test data)."""
 T=table(train_rows,train_req,cent=False);I=request_info(train_req);ok=T['f1_ok']
 return HistGradientBoostingRegressor(max_iter=300,learning_rate=.05,random_state=0).fit(X(T,I)[ok],I['age'][ok])
def prepare(G,R,I,reg):
 """Attach cross-fitted / fixed-model per-record quantities to G (and R's age predictions)."""
 G['rvg_real'],G['rvg_gen']=crossfit_rvg(G,R,I);G['tstr_err']=crossfit_tstr(G,R,I)
 for T in (G,R):
  if 'age_pred' not in T:p=np.full(T['n'],np.nan);ok=T['f1_ok'];p[ok]=reg.predict(X(T,I)[ok]);T['age_pred']=p
 return G
# ---------- measures ----------
def _bands(I,idx):return [(b,idx[I['band'][idx]==b]) for _,_,b in common.BANDS]
def feat_w1(G,R,I,idx,src='f1',keys=None):
 """Mean over age bands and features of W1(generated, real) / SD(real feature over the whole reference set)."""
 keys=keys or (FEATS if src=='f1' else D2);out=[]
 for b,ib in _bands(I,idx):
  vals=[]
  for k in keys:
   g,r=G[f'{src}_{k}'][ib],R[f'{src}_{k}'][ib];g,r=g[np.isfinite(g)],r[np.isfinite(r)];sd=np.nanstd(R[f'{src}_{k}'])
   if len(g)>=5 and len(r)>=5 and sd>0:vals.append(wasserstein_distance(g,r)/sd)
  if vals:out.append(np.mean(vals))
 return float(np.mean(out))
def centile_ks(G,R,I,idx):
 """Mean over bands and features of the KS distance between generated and real centile distributions (spread too)."""
 out=[]
 for b,ib in _bands(I,idx):
  vals=[]
  for j in range(len(FEATS)):
   g,r=G['cent'][ib,j],R['cent'][ib,j];g,r=g[np.isfinite(g)],r[np.isfinite(r)]
   if len(g)>=5 and len(r)>=5:vals.append(ks_2samp(g,r).statistic)
  if vals:out.append(np.mean(vals))
 return float(np.mean(out))
def hr_w1(G,R,I,idx):
 """Heart rate per rhythm label (normal, sinus tachycardia, sinus bradycardia) and age band: W1 to real, in bpm."""
 out=[]
 for l in ('normal','sinus_tachycardia','sinus_bradycardia'):
  il=idx[I[l][idx]]
  for b,ib in _bands(I,il):
   g,r=G['f1_heart_rate_bpm'][ib],R['f1_heart_rate_bpm'][ib];g,r=g[np.isfinite(g)],r[np.isfinite(r)]
   if len(r)>=5 and len(g)>=5:out.append(wasserstein_distance(g,r))
 return float(np.mean(out))
def tstr_mae(G,R,I,idx):e=G['tstr_err'][idx];return float(np.nanmean(e))
# original five (Stage 1-referenced, partly circular for B: secondary only)
def age_centile_bias(G,R,I,idx):
 nm=idx[I['normal'][idx]];return float(np.nanmean([abs(np.nanmedian(G['cent'][nm,j])-.5) for j in range(len(FEATS))]))
def feature_auroc(G,R,I,idx):
 pr,pg=G['rvg_real'][idx],G['rvg_gen'][idx];pr,pg=pr[np.isfinite(pr)],pg[np.isfinite(pg)]
 return float(roc_auc_score(np.r_[np.zeros(len(pr)),np.ones(len(pg))],np.r_[pr,pg]))
def age_mae(G,R,I,idx):p=G['age_pred'][idx];ok=np.isfinite(p);return float(np.mean(np.abs(p[ok]-I['age'][idx][ok])))
def rate_hit(G,R,I,idx):
 c=G['cent'][idx,0];t=I['sinus_tachycardia'][idx]&np.isfinite(c);b=I['sinus_bradycardia'][idx]&np.isfinite(c)
 return float((np.mean(c[t]>.98)+np.mean(c[b]<.02))/2)
def false_early(G,R,I,idx):ok=idx[I['normal'][idx]&G['ect_ok'][idx]];return float(np.mean(G['early'][ok]))
MEASURES={
 'feat_w1_features_py':(lambda G,R,I,i:feat_w1(G,R,I,i,'f1')),
 'feat_w1_dwt':(lambda G,R,I,i:feat_w1(G,R,I,i,'d2')),
 'centile_ks':centile_ks,'hr_w1_bpm':hr_w1,'tstr_age_mae':tstr_mae,
 'age_centile_bias':age_centile_bias,'feature_auroc':feature_auroc,'age_mae':age_mae,'rate_hit':rate_hit,'false_early_beats':false_early}
DIRECTION={k:-1 for k in MEASURES};DIRECTION['rate_hit']=1
STAGE1_REFERENCED={'age_centile_bias','rate_hit'}   # reported, labelled partly circular for B
def real_reference(R,I,idx):
 """The real set scored as if it were an arm, where that is meaningful (Stage 1-referenced measures only)."""
 return {'age_centile_bias':age_centile_bias(R,R,I,idx),'age_mae':age_mae(R,R,I,idx),'rate_hit':rate_hit(R,R,I,idx),'false_early_beats':false_early(R,R,I,idx)}
