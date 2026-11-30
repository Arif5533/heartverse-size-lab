"""Free baseline pilot (development data, exploratory): score the EXISTING pilot outputs of the published baselines
(DiffuSETS and SE-Diff trained from scratch on ZZU, ~20k updates, 102 Hz; diffusion/runs/pilot_*_fair) with the new
measures, next to the improved and original arms. No GPU, no retraining. One sample per request.

  /usr/bin/python3 score_baseline_pilot.py   -> pod1/baseline_pilot_results.json, pod1/baseline_pilot_results.md
"""
import sys,json,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M,fd_full as F
from common import D,OUT,SETS,read_csv,roundtrip
from measure_full import measure_array
from wave_full import crossfit_wave,wave_auroc
BASE={'DiffuSETS_pilot':'runs/pilot_diffusets_fair','SEDiff_pilot':'runs/pilot_sediff_fair'}
ARMS=[('Bstar_pop','B* + population prior (new)'),('Bstar_popkde','B* + population prior, variant'),('Bstar_donor','B* copying a real child'),('Bstar','B* + age-profile targets'),('Astar','A* (no targets)'),
 ('B','B (original)'),('A28','A28 (original)'),('VCG','VCG simulator alone'),('DiffuSETS_finetune_lab','DiffuSETS adult model, fine-tuned on our children'),('DiffuSETS_pilot','DiffuSETS trained from scratch on our children'),('SEDiff_pilot','SE-Diff (our failed rebuild)')]
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def prdc(Eg,Er,k=5):
 d=np.sqrt(((Eg[:,None]-Er[None])**2).sum(-1));rr=np.sort(np.sqrt(((Er[:,None]-Er[None])**2).sum(-1)),1)[:,k];rg=np.sort(np.sqrt(((Eg[:,None]-Eg[None])**2).sum(-1)),1)[:,k]
 return float((d<rr[None]).any(1).mean()),float((d.T<rg[None]).any(1).mean())
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);n=len(req);ids=[r['request_id'] for r in req];out=OUT/'gen_val_pod1';full=np.arange(n)
 for arm,run in BASE.items():
  f=out/arm/'s0_k0.npy';f.parent.mkdir(parents=True,exist_ok=True)
  if not f.exists():np.save(f,np.load(D/run/'generated_external.npy').astype('float16'))
  c=f.with_suffix('.csv')
  if not c.exists():common.write_csv(c,measure_array(np.load(f).astype('float32'),ids));log('measured',arm)
 xr=roundtrip(np.load(SETS/'gen_val/real8.npy'));pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));Er=pca(F.embed_ptbxl(xr));R=M.table(read_csv(OUT/'gen_val/real/real.csv'),req);res={}
 for arm,name in ARMS:
  f=out/arm/'s0_k0.npy'
  if not f.exists():log('missing',arm);continue
  x=np.load(f).astype('float32');rows=read_csv(f.with_suffix('.csv'));G=M.table(rows,req);Eg=pca(F.embed_ptbxl(x));G['wave_real'],G['wave_gen']=crossfit_wave(xr,x,I)
  fd=[F.frechet(Eg[I['band']==b],Er[I['band']==b]) for _,_,b in common.BANDS];p,r_=prdc(Eg,Er);by={r['id']:r for r in rows};e=lambda k:np.array([common.num(by[i].get('ect_'+k)) for i in ids])
  res[arm]={'name':name,'fd_by_band':fd,'fd_mean':float(np.mean(fd)),'recall':r_,'precision':p,'wave_auroc':wave_auroc(G,R,I,full),'false_early_beats_normal':M.false_early(G,R,I,full),
   'rmssd_normal_median':float(np.nanmedian(G['f1_rmssd_ms'][I['normal']])),'pvc_with_pvc':float(np.nanmean(e('v_like')[I['pvc']]>0)),'pac_with_pac':float(np.nanmean(e('a_like')[I['pac']&~I['pvc']]>0)),
   'age_centile_bias':M.age_centile_bias(G,R,I,full),'measured_ok':float(np.mean(G['f1_ok']))}
  log(arm,{k:round(v,3) for k,v in res[arm].items() if isinstance(v,float)})
 (HERE/'pod1/baseline_pilot_results.json').write_text(json.dumps(res,indent=1))
 L=['# Free baseline pilot (development data, exploratory)','','One seed, one sample per request, backup encoder. Real-children floor for the distance: about 3.7 (3.2-4.4).','',
  '| Model | Distance to real | 1-2 y | 3-5 y | 6-9 y | 10-14 y | Recall | Waveform AUROC | False early beats | PVC ok | PAC ok | Age-centile bias |','|---|---|---|---|---|---|---|---|---|---|---|---|']
 for arm,name in ARMS:
  if arm in res:r=res[arm];L.append(f"| {name} | {r['fd_mean']:.1f} | "+' | '.join(f'{v:.1f}' for v in r['fd_by_band'])+f" | {r['recall']:.2f} | {r['wave_auroc']:.3f} | {r['false_early_beats_normal']:.2f} | {r['pvc_with_pvc']:.2f} | {r['pac_with_pac']:.2f} | {r['age_centile_bias']:.3f} |")
 (HERE/'pod1/baseline_pilot_results.md').write_text('\n'.join(L)+'\n');print('\n'.join(L))
