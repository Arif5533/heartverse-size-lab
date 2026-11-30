"""Pre-specified A vs B comparison across seeds, with patient-bootstrap intervals (protocol_seeds.json).

Arms: A20 (age only, 20k steps), A28 (A continued to 28k: compute-matched control), B (simulator pretraining +
profile targets), Bt (profile targets only, 20k), As (simulator pretraining only, 8k + 20k). Seeds: 20261028, 1, 2.
Every run is evaluated with evaluate.py, which writes runs/<run>/eval/records.csv.

  python3 compare.py            # -> results/compare_seeds.json, results/compare_seeds.md
  python3 compare.py --check    # only list which runs are available
"""
from pathlib import Path
import csv,json,sys
import numpy as np
from sklearn.metrics import roc_auc_score
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'results'
SEEDS=[20261028,1,2]
def run_dir(arm,seed):
 if arm=='B' and seed==20261028:return 'runs/B'  # original B, trained on RunPod (CUDA)
 return {'A20':f'runs/A_s{seed}','A28':f'runs/A28_s{seed}','B':f'runs/B_s{seed}','Bt':f'runs/Bt_s{seed}','As':f'runs/As_s{seed}'}[arm]
ARMS=['A20','A28','B','Bt','As']
FEATS=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms','qtc_bazett_ms','qrs_axis_wrapped_deg','p_axis_deg','t_axis_deg','r_v1_mv','s_v1_mv','r_v5_mv','r_v6_mv','s_v6_mv','t_v1_mv','t_v5_mv','rs_ratio_v1','rmssd_ms']
# measure name -> (direction: +1 higher is better, -1 lower is better)
MEASURES={'age_centile_bias':-1,'real_vs_generated_auroc':-1,'age_mae_years':-1,'rate_rhythm_adherence':1,'false_early_beats_normal':-1}
COMPARISONS=[('B','A28','primary: full method vs compute-matched age-only'),('B','A20','B vs original A'),
 ('Bt','A20','profile targets alone (20k vs 20k)'),('As','A28','simulator pretraining alone (28k vs 28k)'),
 ('B','Bt','adding simulator pretraining to targets'),('B','As','adding targets to simulator pretraining')]
N_BOOT=2000;BOOT_SEED=20261117
def f(v):
 try:return float(v)
 except (TypeError,ValueError):return np.nan
def load(path):
 rows=list(csv.DictReader((ROOT/path/'eval/records.csv').open()))
 d={'patient':np.array([r['patient_id'] for r in rows]),'age':np.array([f(r['age']) for r in rows])}
 for k in ('normal','sinus_tachycardia','sinus_bradycardia'):d[k]=np.array([r[k]=='1' for r in rows])
 for s in ('gen','real'):
  d[s+'_cent']=np.array([[f(r[f'{s}_cent_{k}']) for k in FEATS] for r in rows])
  for k in ('ok','v_like','a_like','rvg_prob','age_pred'):d[f'{s}_{k}']=np.array([f(r[f'{s}_{k}']) for r in rows])
 return d
def measures(d,idx,src='gen'):
 """All five measures on the records idx (indices may repeat: bootstrap)."""
 out={};c=d[src+'_cent'][idx];nm=d['normal'][idx]
 meds=[np.nanmedian(c[nm,j]) for j in range(len(FEATS))];out['age_centile_bias']=float(np.nanmean(np.abs(np.array(meds)-.5)))
 if src=='gen':
  pr,pg=d['real_rvg_prob'][idx],d['gen_rvg_prob'][idx];pr,pg=pr[np.isfinite(pr)],pg[np.isfinite(pg)]
  out['real_vs_generated_auroc']=float(roc_auc_score(np.r_[np.zeros(len(pr)),np.ones(len(pg))],np.r_[pr,pg]))
 else:out['real_vs_generated_auroc']=np.nan
 ap=d[src+'_age_pred'][idx];ok=np.isfinite(ap);out['age_mae_years']=float(np.mean(np.abs(ap[ok]-d['age'][idx][ok])))
 hr=c[:,0];t=d['sinus_tachycardia'][idx]&np.isfinite(hr);b=d['sinus_bradycardia'][idx]&np.isfinite(hr)
 out['rate_rhythm_adherence']=float((np.mean(hr[t]>.98)+np.mean(hr[b]<.02))/2)
 okn=nm&(d[src+'_ok'][idx]==1);early=(d[src+'_a_like'][idx]>0)|(d[src+'_v_like'][idx]>0)
 out['false_early_beats_normal']=float(np.mean(early[okn]))
 return out
def main():
 avail={(a,s):(ROOT/run_dir(a,s)/'eval/records.csv').exists() for a in ARMS for s in SEEDS}
 if '--check' in sys.argv:
  for k,v in avail.items():print(k,run_dir(*k),'ready' if v else 'missing')
  return
 missing=[k for k,v in avail.items() if not v]
 if missing:sys.exit(f'missing runs: {missing}')
 D={(a,s):load(run_dir(a,s)) for a in ARMS for s in SEEDS}
 ref=D[('B',20261028)];pats=np.unique(ref['patient'])
 for d in D.values():assert (d['patient']==ref['patient']).all(),'all runs must use the same gen_val records'
 by_p={p:np.where(ref['patient']==p)[0] for p in pats}
 full=np.arange(len(ref['patient']))
 point={(a,s):measures(D[(a,s)],full) for a in ARMS for s in SEEDS};real=measures(ref,full,'real')
 rng=np.random.default_rng(BOOT_SEED);boot={a:{m:[] for m in MEASURES} for a in ARMS}
 for _ in range(N_BOOT):
  idx=np.concatenate([by_p[p] for p in rng.choice(pats,len(pats))])
  for a in ARMS:
   vals=[measures(D[(a,s)],idx) for s in SEEDS]
   for m in MEASURES:boot[a][m].append(np.mean([v[m] for v in vals]))
 res={'n_records':len(full),'n_patients':len(pats),'seeds':SEEDS,'n_boot':N_BOOT,'real_reference':real,'arms':{},'comparisons':[]}
 for a in ARMS:
  res['arms'][a]={m:{'mean_over_seeds':float(np.mean([point[(a,s)][m] for s in SEEDS])),'per_seed':[point[(a,s)][m] for s in SEEDS],
   'ci95':[float(np.percentile(boot[a][m],2.5)),float(np.percentile(boot[a][m],97.5))]} for m in MEASURES}
 for x,y,why in COMPARISONS:
  comp={'arm':x,'versus':y,'question':why,'measures':{}}
  for m,sgn in MEASURES.items():
   diff=np.array(boot[x][m])-np.array(boot[y][m]);pt=res['arms'][x][m]['mean_over_seeds']-res['arms'][y][m]['mean_over_seeds']
   lo,hi=float(np.percentile(diff,2.5)),float(np.percentile(diff,97.5))
   every_seed=all(sgn*(point[(x,s)][m]-point[(y,s)][m])>0 for s in SEEDS)
   better=(sgn*lo>0 if sgn>0 else sgn*hi>0) and every_seed;worse=(sgn*hi<0 if sgn>0 else sgn*lo<0)
   comp['measures'][m]={'difference':pt,'ci95':[lo,hi],'better_in_every_seed':every_seed,'verdict':'better' if better else ('worse' if worse else 'no clear difference')}
  v=[c['verdict'] for c in comp['measures'].values()]
  comp['overall']='better' if v.count('better')>=3 and 'worse' not in v else ('mixed' if 'better' in v else 'not better')
  res['comparisons'].append(comp)
 OUT.mkdir(exist_ok=True);(OUT/'compare_seeds.json').write_text(json.dumps(res,indent=1))
 L=['# A vs B across seeds (pre-specified, protocol_seeds.json)','',f"{res['n_records']} gen_val records, {res['n_patients']} patients, seeds {SEEDS}, {N_BOOT} patient-bootstrap resamples.",'',
  '| Measure (better) | '+' | '.join(ARMS)+' | Real |','|---|'+'---|'*(len(ARMS)+1)]
 for m,sgn in MEASURES.items():
  L.append(f"| {m} ({'higher' if sgn>0 else 'lower'}) | "+' | '.join(f"{res['arms'][a][m]['mean_over_seeds']:.3f} [{res['arms'][a][m]['ci95'][0]:.3f}, {res['arms'][a][m]['ci95'][1]:.3f}]" for a in ARMS)+f" | {real[m]:.3f} |")
 for c in res['comparisons']:
  L+=['',f"## {c['arm']} vs {c['versus']}: {c['question']} -> **{c['overall']}**",'','| Measure | Difference [95% CI] | Every seed | Verdict |','|---|---|---|---|']
  for m,r in c['measures'].items():L.append(f"| {m} | {r['difference']:+.3f} [{r['ci95'][0]:+.3f}, {r['ci95'][1]:+.3f}] | {r['better_in_every_seed']} | {r['verdict']} |")
 (OUT/'compare_seeds.md').write_text('\n'.join(L)+'\n');print('\n'.join(L))
if __name__=='__main__':main()
