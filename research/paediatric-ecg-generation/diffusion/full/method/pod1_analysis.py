"""Pod run 1 analysis (development data, exploratory): original and improved arms on gen_val, one seed and one
sample per request (out/gen_val_pod1). Encoder: ptbxl_cnn (backup). Reference = round-trip real gen_val ECGs,
(a) all and (b) only requests whose real ECG passes the artifact rule (no lead above 5 mV).

  /usr/bin/python3 pod1_analysis.py   -> method/pod1/pod1_results.json, pod1_results.md
"""
import sys,json,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M,fd_full as F
from common import D,OUT,SETS,read_csv,roundtrip
from wave_full import crossfit_wave,wave_auroc
ARMS=['A28','B','B_donor','Bfix','VCG','Astar','Bstar','Bstar_donor']
NAMES={'A28':'A28 (original, no knowledge)','B':'B (original, profile targets)','B_donor':'B + real-child targets','Bfix':'B + simulator start','VCG':'VCG simulator alone',
 'Astar':'A* (new: rhythm + clean scale)','Bstar':'B* (new, profile targets + developmental rhythm)','Bstar_donor':'B* + real-child targets and rhythm'}
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def prdc(Eg,Er,k=5):
 d=np.sqrt(((Eg[:,None]-Er[None])**2).sum(-1));rr=np.sort(np.sqrt(((Er[:,None]-Er[None])**2).sum(-1)),1)[:,k];rg=np.sort(np.sqrt(((Eg[:,None]-Eg[None])**2).sum(-1)),1)[:,k]
 return float((d<rr[None]).any(1).mean()),float((d.T<rg[None]).any(1).mean())
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);n=len(req);base=OUT/'gen_val_pod1'
 x8=np.load(SETS/'gen_val/real8.npy').astype('float32');clean=np.abs(x8).max((1,2))<=5.;xr=roundtrip(x8)
 pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));Er=pca(F.embed_ptbxl(xr));R=M.table(read_csv(OUT/'gen_val/real/real.csv'),req)
 tr_req=[{'request_id':r['record_id'],'record_id':r['record_id'],'patient_id':r['patient_id'],'age':r['age'],'male':r['male'],'band':common.band(float(r['age'])),**{l:r[l] for l in common.LABELS}}
  for r in read_csv(D/'data/real.csv') if r['split']=='gen_train']
 reg=M.age_regressor(read_csv(OUT/'gen_train/real/real.csv'),tr_req);full=np.arange(n);res={}
 def fdb(Eg,mask):return [F.frechet(Eg[(I['band']==b)&mask],Er[(I['band']==b)&mask]) for _,_,b in common.BANDS]
 for a in ARMS:
  x=np.load(base/f'{a}/s0_k0.npy').astype('float32');G=M.table(read_csv(base/f'{a}/s0_k0.csv'),req);Eg=pca(F.embed_ptbxl(x));M.prepare(G,R,I,reg)
  G['wave_real'],G['wave_gen']=crossfit_wave(xr,x,I);by={r['id']:r for r in read_csv(base/f'{a}/s0_k0.csv')}
  ect=lambda k:np.array([common.num(by[q['request_id']].get('ect_'+k)) for q in req])
  v,al=ect('v_like'),ect('a_like');fa=fdb(Eg,np.ones(n,bool));fc=fdb(Eg,clean);p,r_=prdc(Eg,Er);pc,rc=prdc(Eg[clean],Er[clean])
  nm=I['normal'];res[a]={'fd_by_band_all':fa,'fd_mean_all':float(np.mean(fa)),'fd_by_band_clean':fc,'fd_mean_clean':float(np.mean(fc)),'precision':p,'recall':r_,'precision_clean':pc,'recall_clean':rc,
   'wave_auroc':wave_auroc(G,R,I,full),'wave_auroc_clean':wave_auroc(G,R,I,np.where(clean)[0]),'feature_auroc':M.feature_auroc(G,R,I,full),
   'false_early_beats_normal':M.false_early(G,R,I,full),'rmssd_normal_median':float(np.nanmedian(G['f1_rmssd_ms'][nm])),
   'pvc_requests_with_pvc_like_beat':float(np.nanmean(v[I['pvc']]>0)),'pac_requests_with_pac_like_beat':float(np.nanmean(al[I['pac']&~I['pvc']]>0)),
   'age_centile_bias':M.age_centile_bias(G,R,I,full),'age_mae':M.age_mae(G,R,I,full),'peak_over_5mV':float(np.mean(np.abs(x).max((1,2))>5))}
  log(a,{k:round(v,3) for k,v in res[a].items() if not isinstance(v,list)})
 by={r['id']:r for r in read_csv(OUT/'gen_val/real/real.csv')};ect=lambda k:np.array([common.num(by[q['request_id']].get('ect_'+k)) for q in req])
 real={'false_early_beats_normal':M.false_early(R,R,I,full),'rmssd_normal_median':float(np.nanmedian(R['f1_rmssd_ms'][I['normal']])),'pvc_requests_with_pvc_like_beat':float(np.nanmean(ect('v_like')[I['pvc']]>0)),
  'pac_requests_with_pac_like_beat':float(np.nanmean(ect('a_like')[I['pac']&~I['pvc']]>0)),'age_centile_bias':M.age_centile_bias(R,R,I,full),'peak_over_5mV':float(np.mean(~clean))}
 tr=pca(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));tb=np.array([r['band'] for r in tr_req]);rng=np.random.default_rng(0);fl=[]
 for _,_,b in common.BANDS:m=(I['band']==b);idx=rng.choice(np.where(tb==b)[0],m.sum(),replace=False);fl.append(F.frechet(tr[idx],Er[m]))
 real['fd_by_band_all_floor_training_children']=fl;real['fd_mean_floor']=float(np.mean(fl))
 (HERE/'pod1').mkdir(exist_ok=True);(HERE/'pod1/pod1_results.json').write_text(json.dumps({'note':'development data, 1 seed, 1 sample, ptbxl_cnn encoder; exploratory','arms':res,'real':real},indent=1))
 L=['# Pod run 1: original vs improved arms (development data, exploratory)','','One training seed, one sample per request, backup encoder. Lower is better unless marked.','',
  '| Arm | Distance to real (all) | Distance (clean real only) | Recall ↑ | Precision ↑ | Waveform AUROC | False early beats (normal) | RMSSD normal, ms | PVC requests with PVC ↑ | PAC requests with PAC ↑ | Age-centile bias |','|---|---|---|---|---|---|---|---|---|---|---|']
 for a in ARMS:
  r=res[a];L.append(f"| {NAMES[a]} | {r['fd_mean_all']:.1f} | {r['fd_mean_clean']:.1f} | {r['recall']:.2f} | {r['precision']:.2f} | {r['wave_auroc']:.3f} | {r['false_early_beats_normal']:.2f} | {r['rmssd_normal_median']:.0f} | {r['pvc_requests_with_pvc_like_beat']:.2f} | {r['pac_requests_with_pac_like_beat']:.2f} | {r['age_centile_bias']:.3f} |")
 L.append(f"| *Real children* | *{real['fd_mean_floor']:.1f} (floor)* | – | – | – | – | *{real['false_early_beats_normal']:.2f}* | *{real['rmssd_normal_median']:.0f}* | *{real['pvc_requests_with_pvc_like_beat']:.2f}* | *{real['pac_requests_with_pac_like_beat']:.2f}* | *{real['age_centile_bias']:.3f}* |")
 L+=['','## Distance to real by age band (all real ECGs)','','| Arm | 1-2 | 3-5 | 6-9 | 10-14 |','|---|---|---|---|---|']
 for a in ARMS:L.append(f"| {NAMES[a]} | "+' | '.join(f'{v:.1f}' for v in res[a]['fd_by_band_all'])+' |')
 L.append('| *Real training children (floor)* | '+' | '.join(f'{v:.1f}' for v in fl)+' |')
 (HERE/'pod1/pod1_results.md').write_text('\n'.join(L)+'\n');print('\n'.join(L))
