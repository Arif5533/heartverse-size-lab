"""Gate 3 pilot comparison (protocol_baselines.json): our B (3 seeds, from the seeds study) vs DiffuSETS and SE-Diff
(one pilot seed each, adapted to ZZU), on the same five measures and gen_val records, with patient-bootstrap
intervals. VCG simulator and ECGSYN are shown for reference.

  python3 compare_baselines.py   -> results/compare_baselines.json, results/compare_baselines.md
"""
import json
import numpy as np
import compare as C
BASELINES={'DiffuSETS':'runs/pilot_diffusets_fair','SE-Diff':'runs/pilot_sediff_fair'}  # amendment 4
REFERENCE={'VCG simulator':'runs/base_vcg','ECGSYN':'runs/base_ecgsyn'}
def main():
 Bd=[C.load(C.run_dir('B',s)) for s in C.SEEDS];O={k:C.load(v) for k,v in {**BASELINES,**REFERENCE}.items()}
 ref=Bd[0];pats=np.unique(ref['patient']);by_p={p:np.where(ref['patient']==p)[0] for p in pats};full=np.arange(len(ref['patient']))
 for d in O.values():assert (d['patient']==ref['patient']).all()
 point={'B':{m:np.mean([C.measures(d,full)[m] for d in Bd]) for m in C.MEASURES}};point.update({k:C.measures(d,full) for k,d in O.items()})
 rng=np.random.default_rng(C.BOOT_SEED);boot={k:{m:[] for m in C.MEASURES} for k in point}
 for _ in range(C.N_BOOT):
  idx=np.concatenate([by_p[p] for p in rng.choice(pats,len(pats))])
  vb=[C.measures(d,idx) for d in Bd]
  for m in C.MEASURES:boot['B'][m].append(np.mean([v[m] for v in vb]))
  for k,d in O.items():
   v=C.measures(d,idx)
   for m in C.MEASURES:boot[k][m].append(v[m])
 res={'arms':{k:{m:{'value':float(point[k][m]),'ci95':[float(np.percentile(boot[k][m],2.5)),float(np.percentile(boot[k][m],97.5))]} for m in C.MEASURES} for k in point},'B_vs':{}}
 for k in BASELINES:
  r={}
  for m,sgn in C.MEASURES.items():
   diff=np.array(boot['B'][m])-np.array(boot[k][m]);lo,hi=np.percentile(diff,[2.5,97.5])
   verdict='B better' if (sgn>0 and lo>0) or (sgn<0 and hi<0) else ('baseline better' if (sgn>0 and hi<0) or (sgn<0 and lo>0) else 'no clear difference')
   r[m]={'difference_B_minus_baseline':float(point['B'][m]-point[k][m]),'ci95':[float(lo),float(hi)],'verdict':verdict}
  v=[x['verdict'] for x in r.values()]
  r['gate']='STOP: baseline clearly better on >=3 measures' if v.count('baseline better')>=3 else 'PASS: B not clearly worse'
  res['B_vs'][k]=r
 C.OUT.mkdir(exist_ok=True);(C.OUT/'compare_baselines.json').write_text(json.dumps(res,indent=1))
 L=['# Gate 3 pilot: B vs published baselines (pre-specified, protocol_baselines.json)','','| Measure (better) | '+' | '.join(point)+' |','|---|'+'---|'*len(point)]
 for m,sgn in C.MEASURES.items():L.append(f"| {m} ({'higher' if sgn>0 else 'lower'}) | "+' | '.join(f"{res['arms'][k][m]['value']:.3f} [{res['arms'][k][m]['ci95'][0]:.3f}, {res['arms'][k][m]['ci95'][1]:.3f}]" for k in point)+' |')
 for k,r in res['B_vs'].items():
  L+=['',f"## B vs {k}: **{r['gate']}**",'','| Measure | B minus baseline [95% CI] | Verdict |','|---|---|---|']
  for m in C.MEASURES:L.append(f"| {m} | {r[m]['difference_B_minus_baseline']:+.3f} [{r[m]['ci95'][0]:+.3f}, {r[m]['ci95'][1]:+.3f}] | {r[m]['verdict']} |")
 (C.OUT/'compare_baselines.md').write_text('\n'.join(L)+'\n');print('\n'.join(L))
if __name__=='__main__':main()
