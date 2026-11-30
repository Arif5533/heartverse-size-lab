"""Stage 1 internal test analysis (protocol stages.stage1_internal_test). Development data (gen_val) only.

Arms: B, A28, B_donor, Bfix (3 training seeds x 3 samples), VCG simulator (1 run x 3 samples), from
out/gen_val/<arm>/s<j>_k<k>.npy/.csv (stage1_run.sh). Decision measures: age-band Fréchet distance (sensitivity
encoder ptbxl_cnn; ECG-FM only on the pod), PRDC recall/precision, waveform AUROC. Primary comparisons: B vs A28,
B_donor, VCG (Holm, family of 3). Supplementary measures: point estimates with 500 resamples, never decisive.

  /usr/bin/python3 stage1_analysis.py   -> out/gen_val/stage1_results.json, out/gen_val/stage1_results.md
"""
import json,time
import numpy as np
import common,metrics_full as M,fd_full as F,stats_full as S
from common import OUT,SETS,read_csv,roundtrip,D
from wave_full import crossfit_wave,wave_auroc
ARMS={'B':3,'A28':3,'B_donor':3,'Bfix':3,'VCG':1}
PRIMARY_OTHERS=['A28','B_donor','VCG']
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def gen_train_embeddings():
 f=OUT/'gen_train/real/emb_ptbxl_cnn.npy'
 if f.exists():return np.load(f)
 allr=read_csv(D/'data/real.csv');idx=[i for i,r in enumerate(allr) if r['split']=='gen_train'];X=np.load(D/'data/real.npz')['x']
 e=np.concatenate([F.embed_ptbxl(roundtrip(X[idx[s:s+1000]])) for s in range(0,len(idx),1000)]);f.parent.mkdir(parents=True,exist_ok=True);np.save(f,e);return e
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);base=OUT/'gen_val'
 R=M.table(read_csv(base/'real/real.csv'),req);pca=F.PCA(gen_train_embeddings())
 xr=roundtrip(np.load(SETS/'gen_val/real8.npy'));R['emb']=pca(F.embed_ptbxl(xr))
 tr_req=[{'request_id':r['record_id'],'record_id':r['record_id'],'patient_id':r['patient_id'],'age':r['age'],'male':r['male'],'band':common.band(float(r['age'])),**{l:r[l] for l in common.LABELS}}
  for r in read_csv(D/'data/real.csv') if r['split']=='gen_train']
 reg=M.age_regressor(read_csv(OUT/'gen_train/real/real.csv'),tr_req)
 arms={}
 for a,nj in ARMS.items():
  arms[a]=[]
  for j in range(nj):
   run=[]
   for k in range(3):
    x=np.load(base/f'{a}/s{j}_k{k}.npy').astype('float32');G=M.table(read_csv(base/f'{a}/s{j}_k{k}.csv'),req)
    G['emb']=pca(F.embed_ptbxl(x));M.prepare(G,R,I,reg);G['wave_real'],G['wave_gen']=crossfit_wave(xr,x,I)
    for q,v in F.prdc_indicators(G['emb'],R['emb'],I).items():G['prdc_'+q]=v
    G['measured_ok']=float(np.mean(G['f1_ok']));run.append(G);log(a,j,k,'prepared')
   arms[a].append(run)
 core={'age_fd':lambda G,R,I,i:F.age_fd(G['emb'],R['emb'],I,i),'prdc_recall':lambda G,R,I,i:float(np.nanmean(G['prdc_recall'][i])),
  'prdc_precision':lambda G,R,I,i:float(np.nanmean(G['prdc_precision'][i])),'wave_auroc':wave_auroc}
 cdir={'age_fd':-1,'prdc_recall':1,'prdc_precision':1,'wave_auroc':-1}
 log('bootstrap core');rc=S.bootstrap(arms,R,I,core,n_boot=2000,log=log)
 log('bootstrap supplementary');rs=S.bootstrap(arms,R,I,M.MEASURES,n_boot=500,seed=20261130,log=log)
 primary=S.compare(rc,'B',PRIMARY_OTHERS,'age_fd',-1)   # Holm over the 3 primary comparisons
 support=[r for m in ('prdc_recall','prdc_precision','wave_auroc') for r in S.compare(rc,'B',PRIMARY_OTHERS+['Bfix'],m,cdir[m],adjust=False)]
 supp=[r for m in M.MEASURES for r in S.compare(rs,'B',['A28','B_donor'],m,M.DIRECTION[m],adjust=False)]
 bands={a:{b:float(np.mean([F.frechet(G['emb'][I['band']==b],R['emb'][I['band']==b]) for run in runs for G in run])) for _,_,b in common.BANDS} for a,runs in arms.items()}
 recall_bands={a:{b:float(np.mean([np.nanmean(G['prdc_recall'][I['band']==b]) for run in runs for G in run])) for _,_,b in common.BANDS} for a,runs in arms.items()}
 res={'note':'Stage 1 internal test on development data (gen_val); exploratory go/no-go, not confirmatory. Encoder: ptbxl_cnn (sensitivity encoder).',
  'point_core':rc['point'],'per_run_core':rc['per_run'],'primary_B_vs':primary,'supporting':support,'point_supplementary':rs['point'],'supplementary_B_vs':supp,
  'fd_by_band':bands,'recall_by_band':recall_bands,'real_reference':M.real_reference(R,I,np.arange(len(req)))}
 (base/'stage1_results.json').write_text(json.dumps(res,indent=1))
 L=['# Stage 1 internal test (development data, exploratory)','','Encoder: ptbxl_cnn (sensitivity). 3 training seeds x 3 samples (VCG: 3 samples). 2,000 patient/seed bootstrap resamples.','',
  '| Arm | Fréchet distance (lower) | Recall (higher) | Precision (higher) | Waveform AUROC (lower) |','|---|---|---|---|---|']
 for a in ARMS:p=rc['point'][a];L.append(f"| {a} | {p['age_fd']:.2f} | {p['prdc_recall']:.3f} | {p['prdc_precision']:.3f} | {p['wave_auroc']:.3f} |")
 L+=['','## Primary: B vs each control on the Fréchet distance (Holm, family of 3)','','| Versus | B minus control [95% CI] | Holm p | Verdict |','|---|---|---|---|']
 for r in primary:L.append(f"| {r['versus']} | {r['difference']:+.2f} [{r['ci95'][0]:+.2f}, {r['ci95'][1]:+.2f}] | {r['p_holm']:.3f} | {r['verdict']} |")
 L+=['','## Fréchet distance by age band','','| Arm | '+' | '.join(b for _,_,b in common.BANDS)+' |','|---|'+'---|'*4]
 for a in ARMS:L.append(f'| {a} | '+' | '.join(f'{bands[a][b]:.1f}' for _,_,b in common.BANDS)+' |')
 (base/'stage1_results.md').write_text('\n'.join(L)+'\n');print('\n'.join(L))
