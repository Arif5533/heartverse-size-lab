"""Exploratory (development data): B* (pod1 checkpoint) with targets + rhythm from the population prior, vs the
pod-run arms. One sample per request. Scores as in pod1_analysis plus closeness to individual training children
in measurement space.   /usr/bin/python3 test_popprior.py  -> pod1/popprior_results.json
"""
import sys,json,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M,fd_full as F
from common import D,OUT,SETS,read_csv,roundtrip
from measure_full import measure_array
from sample_star import generate
from model import TARGETS
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def prdc(Eg,Er,k=5):
 d=np.sqrt(((Eg[:,None]-Er[None])**2).sum(-1));rr=np.sort(np.sqrt(((Er[:,None]-Er[None])**2).sum(-1)),1)[:,k];rg=np.sort(np.sqrt(((Eg[:,None]-Eg[None])**2).sum(-1)),1)[:,k]
 return float((d<rr[None]).any(1).mean()),float((d.T<rg[None]).any(1).mean())
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);n=len(req);ids=[r['request_id'] for r in req];out=OUT/'gen_val_pod1'
 for src,arm in (('population','Bstar_pop2'),):
  f=out/arm/'s0_k0.npy';f.parent.mkdir(parents=True,exist_ok=True)
  if not f.exists():
   x,meta,_=generate('pod1/runs_star/B_s0',req,k=0,source=src);np.save(f,x.astype('float16'));f.with_suffix('.json').write_text(json.dumps(meta,indent=1));log('generated',arm,meta.get('fallback_levels'))
  c=f.with_suffix('.csv')
  if not c.exists():common.write_csv(c,measure_array(np.load(f).astype('float32'),ids));log('measured',arm)
 pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));Er=pca(F.embed_ptbxl(roundtrip(np.load(SETS/'gen_val/real8.npy'))));R=M.table(read_csv(OUT/'gen_val/real/real.csv'),req)
 # measurement-space closeness to individual gen_train children: z-scored 5 intervals + HR-independent axes (8 targets)
 feats={r['record_id']:r for r in read_csv(D/'data/real_features.csv')};tr=[r for r in read_csv(D/'data/real.csv') if r['split']=='gen_train' and feats.get(r['record_id'],{}).get('ok')=='1']
 K=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms','qrs_axis_deg','t_axis_deg','p_axis_deg']
 T=np.array([[common.num(feats[r['record_id']].get(k)) for k in K] for r in tr]);mu,sd=np.nanmean(T,0),np.nanstd(T,0);Zt=np.nan_to_num((T-mu)/sd)
 def nn(rows):
  by={r['id']:r for r in rows};G=np.array([[common.num(by[i].get('f1_'+k)) for k in K] for i in ids]);ok=np.isfinite(G).all(1);Z=(G[ok]-mu)/sd
  return np.array([np.sqrt(((Zt-z)**2).sum(1)).min() for z in Z])
 dr=nn(read_csv(OUT/'gen_val/real/real.csv'));res={'real_val_nn_median':float(np.median(dr))};full=np.arange(n)
 print(f"{'arm':14s} {'FD':>6s}  by band 1-2/3-5/6-9/10-14      recall  prec  early  rmssd  PVC   PAC   bias   NN-dist(median, share below real p5)")
 for arm in ('Bstar_donor','Bstar_pop','Bstar_pop2'):
  x=np.load(out/arm/'s0_k0.npy').astype('float32');rows=read_csv(out/arm/'s0_k0.csv');G=M.table(rows,req);Eg=pca(F.embed_ptbxl(x))
  fd=[F.frechet(Eg[I['band']==b],Er[I['band']==b]) for _,_,b in common.BANDS];p,r_=prdc(Eg,Er);by={r['id']:r for r in rows};e=lambda k:np.array([common.num(by[i].get('ect_'+k)) for i in ids])
  d=nn(rows);nm=I['normal']
  res[arm]={'fd_by_band':fd,'fd_mean':float(np.mean(fd)),'recall':r_,'precision':p,'false_early_beats_normal':M.false_early(G,R,I,full),'rmssd_normal_median':float(np.nanmedian(G['f1_rmssd_ms'][nm])),
   'pvc_with_pvc':float(np.nanmean(e('v_like')[I['pvc']]>0)),'pac_with_pac':float(np.nanmean(e('a_like')[I['pac']&~I['pvc']]>0)),'age_centile_bias':M.age_centile_bias(G,R,I,full),
   'nn_dist_median':float(np.median(d)),'nn_below_real_p5':float((d<np.percentile(dr,5)).mean())}
  q=res[arm];print(f"{arm:14s} {q['fd_mean']:6.2f}  "+'/'.join(f'{v:.1f}' for v in fd).ljust(26)+f" {r_:.2f}    {p:.2f}  {q['false_early_beats_normal']:.2f}   {q['rmssd_normal_median']:.0f}     {q['pvc_with_pvc']:.2f}  {q['pac_with_pac']:.2f}  {q['age_centile_bias']:.3f}  {q['nn_dist_median']:.2f}, {q['nn_below_real_p5']:.3f}",flush=True)
 print('real gen_val children: NN-dist median',round(res['real_val_nn_median'],2),'(share below its own p5 = 0.05 by definition)')
 (HERE/'pod1/popprior2_results.json').write_text(json.dumps(res,indent=1))
