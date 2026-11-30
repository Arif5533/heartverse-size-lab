"""Exploratory weakness profile of B (development data only; gen_val; existing single-sample outputs, 3 seeds of B
and A28, measured with measure_full). Not part of the registered analysis; used to choose what to improve.

  A. label fidelity per requested rhythm          D. waveform: spectrum, extreme amplitudes
  B. per-feature shift and spread vs real, by age  E. beat-to-beat consistency, failures
  C. which features give generated ECGs away       F. developmental amplitude markers (not among B's targets)

  /usr/bin/python3 diagnose_weakness.py   -> out/gen_val/diagnose_weakness.json
"""
import glob,json
import numpy as np
from scipy.signal import welch
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.model_selection import train_test_split
import common
from common import D,OUT,SETS,read_csv,roundtrip,num,FEATS
RUNS={'B':['runs/B','runs/B_s1','runs/B_s2'],'A28':['runs/A28_s20261028','runs/A28_s1','runs/A28_s2']}
EXTRA=['t_v1_mv','rs_ratio_v1','r_v1_mv','s_v1_mv','r_v6_mv','s_v6_mv','r_v5_mv','t_v5_mv','template_corr','beats','rr_sd_ms','p_amp_ii_mv','qtc_bazett_ms']
D2=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms']
def col(rows,k):return np.array([num(r.get(k)) for r in rows])
def load(path,req):
 by={r['id']:r for r in read_csv(path)};rows=[by[q['request_id']] for q in req];T={}
 for k in set(FEATS+EXTRA):
  v=col(rows,'f1_'+k);T[k]=v
 if 'qrs_axis_wrapped_deg' in T and not np.isfinite(T['qrs_axis_wrapped_deg']).any():
  a=col(rows,'f1_qrs_axis_deg');T['qrs_axis_wrapped_deg']=np.where(a<-90,a+360,a)
 for k in D2:T['d2_'+k]=col(rows,'d2_'+k)
 T['ok']=col(rows,'f1_ok')==1;T['d2_ok']=col(rows,'d2_ok')==1
 for k in ('v_like','a_like','premature'):T[k]=col(rows,'ect_'+k)
 T['ect_ok']=col(rows,'ect_ok')==1;return T
def iqr(v):v=v[np.isfinite(v)];return float(np.subtract(*np.percentile(v,[75,25]))) if len(v)>4 else np.nan
def med(v):v=v[np.isfinite(v)];return float(np.median(v)) if len(v) else np.nan
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');n=len(req);band=np.array([q['band'] for q in req]);lab={l:np.array([q[l]=='1' for q in req]) for l in common.LABELS}
 R=load(OUT/'gen_val/real/real.csv',req);G={a:[load(OUT/f'gen_val_old_cache/{a}/s{j}_k0.csv',req) for j in range(3)] for a in RUNS}
 avg=lambda a,f:float(np.nanmean([f(T) for T in G[a]]));out={}
 # A. label fidelity
 A={}
 for l,key,what in (('pvc','v_like','has a wide early beat'),('pac','a_like','has a narrow early beat'),('normal','premature','has ANY early beat (should be rare)'),('sinus_arrhythmia','premature','has any early beat')):
  m=lab[l];A[f'{l}: {what}']={'n':int(m.sum()),'real':float(np.mean(R[key][m&R['ect_ok']]>0)),**{a:avg(a,lambda T:np.mean(T[key][m&T['ect_ok']]>0)) for a in RUNS}}
 for l in ('sinus_tachycardia','sinus_bradycardia','normal','sinus_arrhythmia'):
  m=lab[l];A[f'{l}: median heart rate']={'n':int(m.sum()),'real':med(R['heart_rate_bpm'][m]),**{a:avg(a,lambda T:med(T['heart_rate_bpm'][m])) for a in RUNS}}
  A[f'{l}: heart-rate IQR']={'real':iqr(R['heart_rate_bpm'][m]),**{a:avg(a,lambda T:iqr(T['heart_rate_bpm'][m])) for a in RUNS}}
 m=lab['sinus_arrhythmia'];A['sinus_arrhythmia: median RMSSD ms']={'real':med(R['rmssd_ms'][m]),**{a:avg(a,lambda T:med(T['rmssd_ms'][m])) for a in RUNS}}
 m=lab['normal'];A['normal: median RMSSD ms']={'real':med(R['rmssd_ms'][m]),**{a:avg(a,lambda T:med(T['rmssd_ms'][m])) for a in RUNS}}
 out['A_label_fidelity']=A
 # B. per-feature shift (in real IQRs) and spread ratio (IQR gen / IQR real), by band
 Bt={}
 for k in FEATS+['d2_'+k for k in D2]:
  Bt[k]={}
  for _,_,b in common.BANDS:
   m=band==b;ri=iqr(R[k][m]);rm=med(R[k][m])
   Bt[k][b]={a:{'shift':avg(a,lambda T:(med(T[k][m])-rm)/ri),'spread':avg(a,lambda T:iqr(T[k][m])/ri)} for a in RUNS}
 out['B_feature_shift_spread']=Bt
 # C. what gives B away: permutation importance of a real-vs-B classifier on features + age
 age=np.array([float(q['age']) for q in req]);C={}
 for a in RUNS:
  Xs,ys=[],[]
  for T in G[a]:Xs.append(np.c_[np.stack([T[k] for k in FEATS],1)[T['ok']],age[T['ok']]]);ys.append(np.ones(T['ok'].sum()))
  Xs.append(np.c_[np.stack([R[k] for k in FEATS],1)[R['ok']],age[R['ok']]]);ys.append(np.zeros(R['ok'].sum()))
  X,y=np.concatenate(Xs),np.concatenate(ys);Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=.3,random_state=0,stratify=y)
  clf=HistGradientBoostingClassifier(max_iter=200,learning_rate=.05,random_state=0,class_weight='balanced').fit(Xtr,ytr)
  pi=permutation_importance(clf,Xte,yte,scoring='roc_auc',n_repeats=5,random_state=0).importances_mean
  C[a]=dict(sorted(zip(FEATS+['age'],[float(v) for v in pi]),key=lambda kv:-kv[1])[:8])
 out['C_giveaway_features_auc_drop']=C
 # D. waveform: spectrum and extremes (8 independent leads at 500 Hz after the same round trip)
 xr=roundtrip(np.load(SETS/'gen_val/real8.npy'));IND=[0,1,6,7,8,9,10,11];edges=[(0.5,5),(5,15),(15,40),(40,100)]
 def spec(x):
  f,p=welch(x[:,IND],fs=500,nperseg=1024,axis=-1);p=np.median(p,(0,1));return {f'{lo}-{hi}Hz':float(p[(f>=lo)&(f<hi)].sum()) for lo,hi in edges}
 sr=spec(xr);Dw={'real_band_power':sr}
 for a,runs in RUNS.items():
  ss=[];ext=[];flat=[];drift=[]
  for run in runs:
   x=np.load(sorted(glob.glob(str(D/run/'eval/generated_n1004_s50_g1.5_step*.npy')))[0]).astype('float32');s=spec(x);ss.append({k:s[k]/sr[k] for k in s})
   mx=np.abs(x).max((1,2));ext.append([float(np.mean(mx>5)),float(np.mean(mx>10)),float(mx.max())])
   drift.append(float(np.median(np.abs(x[:,1,:500].mean(-1)-x[:,1,-500:].mean(-1)))))
  Dw[a]={'band_power_ratio_to_real':{k:float(np.mean([s[k] for s in ss])) for k in ss[0]},'frac_ecgs_peak_over_5mV':float(np.mean([e[0] for e in ext])),'frac_over_10mV':float(np.mean([e[1] for e in ext])),'max_mV':float(np.max([e[2] for e in ext])),'lead_II_start_end_offset_mV':float(np.mean(drift))}
 mxr=np.abs(xr).max((1,2));Dw['real']={'frac_ecgs_peak_over_5mV':float(np.mean(mxr>5)),'frac_over_10mV':float(np.mean(mxr>10)),'max_mV':float(mxr.max()),'lead_II_start_end_offset_mV':float(np.median(np.abs(xr[:,1,:500].mean(-1)-xr[:,1,-500:].mean(-1))))}
 out['D_waveform']=Dw
 # E. consistency and failures
 out['E_consistency']={'median beat-to-template correlation':{'real':med(R['template_corr']),**{a:avg(a,lambda T:med(T['template_corr'])) for a in RUNS}},
  'features.py failure rate':{'real':float(1-R['ok'].mean()),**{a:avg(a,lambda T:1-T['ok'].mean()) for a in RUNS}},
  'dwt delineator failure rate':{'real':float(1-R['d2_ok'].mean()),**{a:avg(a,lambda T:1-T['d2_ok'].mean()) for a in RUNS}},
  'P wave not found (PR missing)':{'real':float(np.mean(~np.isfinite(R['pr_ms'][R['ok']]))),**{a:avg(a,lambda T:np.mean(~np.isfinite(T['pr_ms'][T['ok']]))) for a in RUNS}}}
 # F. developmental amplitude markers by age band (medians); not among B's 8 targets
 F={}
 for k,name in (('t_v1_mv','T wave in V1 (mV; negative in young children)'),('rs_ratio_v1','R/S ratio in V1 (falls with age)'),('r_v6_mv','R in V6 (mV)'),('s_v1_mv','S in V1 (mV)')):
  F[name]={b:{'real':med(R[k][band==b]),**{a:avg(a,lambda T:med(T[k][band==b])) for a in RUNS}} for _,_,b in common.BANDS}
 F['T in V1 positive (>0.05 mV), fraction']={b:{'real':float(np.nanmean(R['t_v1_mv'][(band==b)&R['ok']]>.05)),**{a:avg(a,lambda T:np.nanmean(T['t_v1_mv'][(band==b)&T['ok']]>.05)) for a in RUNS}} for _,_,b in common.BANDS}
 out['F_developmental_amplitude_markers']=F
 (OUT/'gen_val/diagnose_weakness.json').write_text(json.dumps(out,indent=1))
 r3=lambda v:round(v,3) if isinstance(v,float) else v
 print('== A. label fidelity');[print(f'{k:48s}',{kk:r3(vv) for kk,vv in v.items()}) for k,v in A.items()]
 print('\n== B. worst feature shifts / spreads for B (shift in real IQRs; spread = IQR ratio)')
 flat=[(k,b,Bt[k][b]['B']['shift'],Bt[k][b]['B']['spread'],Bt[k][b]['A28']['shift'],Bt[k][b]['A28']['spread']) for k in Bt for b in Bt[k]]
 for k,b,s,sp,s2,sp2 in sorted(flat,key=lambda t:-abs(t[2]))[:14]:print(f'shift  {k:24s} {b:6s} B {s:+.2f}  A28 {s2:+.2f}')
 for k,b,s,sp,s2,sp2 in sorted(flat,key=lambda t:t[3])[:14]:print(f'spread {k:24s} {b:6s} B {sp:.2f}  A28 {sp2:.2f}')
 print('mean spread over features/bands: B',round(float(np.nanmean([t[3] for t in flat])),3),'A28',round(float(np.nanmean([t[5] for t in flat])),3))
 print('\n== C. giveaway features (AUROC drop when shuffled)');[print(a,{k:round(v,3) for k,v in C[a].items()}) for a in C]
 print('\n== D. waveform');[print(k,{kk:(r3(vv) if not isinstance(vv,dict) else {a:round(b,2) for a,b in vv.items()}) for kk,vv in v.items()} if isinstance(v,dict) else v) for k,v in Dw.items()]
 print('\n== E.');[print(f'{k:40s}',{kk:r3(vv) for kk,vv in v.items()}) for k,v in out['E_consistency'].items()]
 print('\n== F. developmental amplitude markers (medians by band)')
 for name,v in F.items():print(name);[print('   ',b,{kk:r3(vv) for kk,vv in d.items()}) for b,d in v.items()]
