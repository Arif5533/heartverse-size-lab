"""End-to-end smoke test of the full-study analysis on DEVELOPMENT data only (gen_val; existing single-sample
outputs of B and A28, 3 training seeds each). Exercises: round-trip real reference, both delineators, all
secondary measures, the embedding endpoint with the sensitivity encoder (ptbxl_cnn), PRDC, the two-level
bootstrap and Holm. Numbers are exploratory and are NOT results of the full study.

  /usr/bin/python3 smoke_compare.py [n_boot]     -> out/gen_val/smoke_compare.json
"""
import sys,json,time
import numpy as np
import common
from common import OUT,SETS,read_csv,roundtrip,D
import metrics_full as M,fd_full as F,stats_full as S
from wave_full import crossfit_wave,wave_auroc
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def gen_train_embeddings():
 f=OUT/'gen_train/real/emb_ptbxl_cnn.npy'
 if f.exists():return np.load(f)
 allr=read_csv(D/'data/real.csv');idx=[i for i,r in enumerate(allr) if r['split']=='gen_train'];X=np.load(D/'data/real.npz')['x']
 e=np.concatenate([F.embed_ptbxl(roundtrip(X[idx[s:s+1000]])) for s in range(0,len(idx),1000)]);f.parent.mkdir(parents=True,exist_ok=True);np.save(f,e);return e
if __name__=='__main__':
 n_boot=int(sys.argv[1]) if len(sys.argv)>1 else 200
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);base=OUT/'gen_val'
 log('tables');R=M.table(read_csv(base/'real/real.csv'),req)
 arms={a:[[M.table(read_csv(OUT/'gen_val_old_cache'/f'{a}/s{j}_k0.csv'),req)] for j in range(3)] for a in ('B','A28')}
 tr_req=[{'request_id':r['record_id'],'record_id':r['record_id'],'patient_id':r['patient_id'],'age':r['age'],'male':r['male'],'band':common.band(float(r['age'])),**{l:r[l] for l in common.LABELS}}
  for r in read_csv(D/'data/real.csv') if r['split']=='gen_train']
 log('age regressor (real gen_train round trip)');reg=M.age_regressor(read_csv(OUT/'gen_train/real/real.csv'),tr_req)
 log('embeddings');pca=F.PCA(gen_train_embeddings());log('PCA explained',round(pca.explained,3))
 xr=roundtrip(np.load(SETS/'gen_val/real8.npy'));R['emb']=pca(F.embed_ptbxl(xr))
 import glob
 for a,runs in arms.items():
  for j,(G,) in enumerate(runs):
   x=np.load(sorted(glob.glob(str(D/(['runs/B','runs/B_s1','runs/B_s2'] if a=='B' else ['runs/A28_s20261028','runs/A28_s1','runs/A28_s2'])[j]/'eval/generated_n1004_s50_g1.5_step*.npy')))[0]).astype('float32')
   G['emb']=pca(F.embed_ptbxl(x));M.prepare(G,R,I,reg);G['wave_real'],G['wave_gen']=crossfit_wave(xr,x,I)
   for k,v in F.prdc_indicators(G['emb'],R['emb'],I).items():G['prdc_'+k]=v
   log(a,j,'prepared')
 measures=dict(M.MEASURES)
 measures['wave_auroc']=wave_auroc
 measures['age_fd_ptbxl']=lambda G,R,I,i:F.age_fd(G['emb'],R['emb'],I,i)
 for k in ('precision','density','recall','coverage'):measures['prdc_'+k]=(lambda k:lambda G,R,I,i:float(np.nanmean(G['prdc_'+k][i])))(k)
 direction=dict(M.DIRECTION);direction.update({'wave_auroc':-1,'age_fd_ptbxl':-1,'prdc_precision':1,'prdc_density':1,'prdc_recall':1,'prdc_coverage':1})
 log('bootstrap',n_boot);res=S.bootstrap(arms,R,I,measures,n_boot=n_boot,log=log)
 rows=[]
 for m in measures:rows+=S.compare(res,'B',['A28'],m,direction[m],adjust=False)
 out={'note':'SMOKE TEST on development data (gen_val, single sample per run); exploratory, not a study result','n_boot':n_boot,'point':res['point'],'per_run':res['per_run'],
  'real_reference':M.real_reference(R,I,np.arange(len(req))),'B_vs_A28':rows}
 (base/'smoke_compare.json').write_text(json.dumps(out,indent=1))
 print(f"{'measure':22s} {'B':>8s} {'A28':>8s}  diff [95% CI]                verdict")
 for r in rows:print(f"{r['measure']:22s} {res['point']['B'][r['measure']]:8.3f} {res['point']['A28'][r['measure']]:8.3f}  {r['difference']:+.3f} [{r['ci95'][0]:+.3f}, {r['ci95'][1]:+.3f}]  {r['verdict']}")
 print('real reference:',{k:round(v,3) for k,v in out['real_reference'].items()})
