"""Prior revision 2 (age-dependent breathing rhythm + amplitude calibration from gen_train), same frozen network, 3 samples per request.
Copy of freeze_dev_score.py with the arm as a variable; exploratory, development data.
  /usr/bin/python3 score_rev2.py -> pod3/rev2_dev_results.json
Original header:
Amplitude model (pod3/runs_star/Bamp_s0) + population prior (popprior defaults of Nov 30 2026) + guidance 1.5 +
beat-type guidance 1.0. Generates samples 1 and 2 (sample 0 = Bamp_pop4/s0_k0), measures them, then reports every
measure per sample and its mean, against clean real ECGs (primary) and all real ECGs.
  /usr/bin/python3 freeze_dev_score.py  -> pod3/frozen_dev_results.json
"""
import sys,json,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M,fd_full as F
from common import OUT,SETS,read_csv,roundtrip,num
from sample_star import generate
from measure_full import measure_array
from wave_full import crossfit_wave,wave_auroc
B=[b for _,_,b in common.BANDS]
def prdc(Eg,Er,k=5):
 d=np.sqrt(((Eg[:,None]-Er[None])**2).sum(-1));rr=np.sort(np.sqrt(((Er[:,None]-Er[None])**2).sum(-1)),1)[:,k];rg=np.sort(np.sqrt(((Eg[:,None]-Eg[None])**2).sum(-1)),1)[:,k]
 return float((d<rr[None]).any(1).mean()),float((d.T<rg[None]).any(1).mean())
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);n=len(req);ids=[r['request_id'] for r in req];full=np.arange(n);out=OUT/'gen_val_pod1/Bamp_rev2';out.mkdir(exist_ok=True)
 for k in (0,1,2):
  f=out/f's0_k{k}.npy'
  if not f.exists():x,meta,_=generate('pod3/runs_star/Bamp_s0',req,k=k,source='population',beat_guidance=1.0);np.save(f,x.astype('float16'));f.with_suffix('.json').write_text(json.dumps({**meta,'beat_guidance':1.0,'prior':'revision 2'},indent=1));print(time.strftime('%H:%M:%S'),'generated sample',k,flush=True)
  if not f.with_suffix('.csv').exists():common.write_csv(f.with_suffix('.csv'),measure_array(np.load(f).astype('float32'),ids))
 x8=np.load(SETS/'gen_val/real8.npy').astype('float32');clean=np.abs(x8).max((1,2))<=5;xr=roundtrip(x8);pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));Er=pca(F.embed_ptbxl(xr))
 Rrows=read_csv(OUT/'gen_val/real/real.csv');R=M.table(Rrows,req);Rb={r['id']:r for r in Rrows};col=lambda T,k:np.array([num(T[i].get('f1_'+k)) for i in ids]);iqr=lambda v:np.subtract(*np.nanpercentile(v,[75,25]))
 AK=['t_v1_mv','r_v1_mv','s_v1_mv','r_v6_mv','s_v6_mv','t_v5_mv'];S=[]
 for k in (0,1,2):
  x=np.load(out/f's0_k{k}.npy').astype('float32');rows=read_csv(out/f's0_k{k}.csv');G=M.table(rows,req);Gb={r['id']:r for r in rows};Eg=pca(F.embed_ptbxl(x));G['wave_real'],G['wave_gen']=crossfit_wave(xr,x,I)
  e=lambda q:np.array([num(Gb[i].get('ect_'+q)) for i in ids]);p,r_=prdc(Eg[clean],Er[clean]);ci=np.where(clean)[0]
  S.append({'fd_clean_by_band':[F.frechet(Eg[(I['band']==b)&clean],Er[(I['band']==b)&clean]) for b in B],'fd_all_by_band':[F.frechet(Eg[I['band']==b],Er[I['band']==b]) for b in B],'recall_clean':r_,'precision_clean':p,
   'wave_auroc_clean':wave_auroc(G,R,I,ci),'false_early_beats_normal':M.false_early(G,R,I,full),'pvc_ok':float(np.nanmean(e('v_like')[I['pvc']]>0)),'pac_ok':float(np.nanmean(e('a_like')[I['pac']&~I['pvc']]>0)),
   'amp_spread_vs_clean_real':float(np.mean([iqr(col(Gb,q)[I['band']==b])/iqr(col(Rb,q)[(I['band']==b)&clean]) for q in AK for b in B])),'peak_over_5mV':float(np.mean(np.abs(x).max((1,2))>5)),
   't_v1_positive_by_band':[float(np.nanmean(col(Gb,'t_v1_mv')[I['band']==b]>.05)) for b in B]})
  s=S[-1];s['fd_clean']=float(np.mean(s['fd_clean_by_band']));s['fd_all']=float(np.mean(s['fd_all_by_band']));print(time.strftime('%H:%M:%S'),'sample',k,{q:round(v,3) for q,v in s.items() if isinstance(v,float)},flush=True)
 keys=[q for q,v in S[0].items() if isinstance(v,float)];mean={q:float(np.mean([s[q] for s in S])) for q in keys};sd={q:float(np.std([s[q] for s in S])) for q in keys}
 mean['fd_clean_by_band']=np.mean([s['fd_clean_by_band'] for s in S],0).tolist();mean['t_v1_positive_by_band']=np.mean([s['t_v1_positive_by_band'] for s in S],0).tolist()
 real={'t_v1_positive_by_band_clean':[float(np.nanmean(col(Rb,'t_v1_mv')[(I['band']==b)&clean]>.05)) for b in B],'false_early_beats_normal_clean':float(np.mean([ (num(Rb[i].get('ect_a_like'))>0 or num(Rb[i].get('ect_v_like'))>0) for i,m in zip(ids,I['normal']&clean) if m]))}
 (HERE/'pod3/rev2_dev_results.json').write_text(json.dumps({'note':'development data, 1 training seed, 3 samples, ptbxl_cnn encoder; exploratory','per_sample':S,'mean':mean,'sd_over_samples':sd,'real':real},indent=1))
 print('\nMEAN over 3 samples (sd):');[print(f'  {q:28s} {mean[q]:.3f} ({sd[q]:.3f})') for q in keys];print('  distance to clean real by band',[round(v,1) for v in mean['fd_clean_by_band']],'| T V1 positive by band',[round(v,2) for v in mean['t_v1_positive_by_band']],'| clean real',[round(v,2) for v in real['t_v1_positive_by_band_clean']],'| clean real false early beats',round(real['false_early_beats_normal_clean'],3))
