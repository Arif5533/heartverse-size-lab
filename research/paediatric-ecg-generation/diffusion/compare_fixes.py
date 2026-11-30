"""Final test of the overnight fix (protocol_fixes.json), on the REPORT half of gen_val only.
Arms: B (usual sampling, 3 seeds), Bfix (chosen configuration, 3 seeds), A28 (3 seeds), DiffuSETS and SE-Diff (1 pilot
seed each). Same five measures and patient bootstrap as compare.py; the decision rule of protocol_seeds.json for
multi-seed comparisons (95% CI excludes 0 in favour AND better in every seed), the CI rule for single-seed baselines.
  python3 compare_fixes.py   -> results/compare_fixes.json, results/compare_fixes.md
"""
import json
import numpy as np
import compare as C
SEEDS=C.SEEDS
def rd(a,s):
 return {'B':C.run_dir('B',s),'Bfix':f'runs/Bfix_s{s}','A28':C.run_dir('A28',s)}[a]
SINGLE={'DiffuSETS':'runs/pilot_diffusets_fair','SE-Diff':'runs/pilot_sediff_fair'}
def main():
 sp=json.loads((C.ROOT/'results/tune_report_split.json').read_text());rep=set(sp['report_patients'])
 D={(a,s):C.load(rd(a,s)) for a in ('B','Bfix','A28') for s in SEEDS};O={k:C.load(v) for k,v in SINGLE.items()}
 ref=D[('B',SEEDS[0])];idx_all=np.array([i for i,p in enumerate(ref['patient']) if p in rep])
 for d in list(D.values())+list(O.values()):assert (d['patient']==ref['patient']).all()
 pats=np.unique(ref['patient'][idx_all]);by_p={p:idx_all[ref['patient'][idx_all]==p] for p in pats}
 multi=['B','Bfix','A28'];point={a:{m:np.mean([C.measures(D[(a,s)],idx_all)[m] for s in SEEDS]) for m in C.MEASURES} for a in multi}
 per_seed={a:{m:[C.measures(D[(a,s)],idx_all)[m] for s in SEEDS] for m in C.MEASURES} for a in multi}
 point.update({k:C.measures(d,idx_all) for k,d in O.items()});real=C.measures(ref,idx_all,'real')
 rng=np.random.default_rng(C.BOOT_SEED);boot={k:{m:[] for m in C.MEASURES} for k in point}
 for _ in range(C.N_BOOT):
  idx=np.concatenate([by_p[p] for p in rng.choice(pats,len(pats))])
  for a in multi:
   v=[C.measures(D[(a,s)],idx) for s in SEEDS]
   for m in C.MEASURES:boot[a][m].append(np.mean([x[m] for x in v]))
  for k,d in O.items():
   v=C.measures(d,idx)
   for m in C.MEASURES:boot[k][m].append(v[m])
 res={'subset':'report half','n_records':int(len(idx_all)),'n_patients':int(len(pats)),'real_reference':real,
  'arms':{k:{m:{'value':float(point[k][m]),'ci95':[float(np.percentile(boot[k][m],2.5)),float(np.percentile(boot[k][m],97.5))]} for m in C.MEASURES} for k in point},'comparisons':[]}
 for x,y in [('Bfix','B'),('Bfix','A28'),('Bfix','DiffuSETS'),('Bfix','SE-Diff'),('B','A28')]:
  c={'arm':x,'versus':y,'measures':{}}
  for m,sgn in C.MEASURES.items():
   diff=np.array(boot[x][m])-np.array(boot[y][m]);lo,hi=np.percentile(diff,[2.5,97.5])
   every=all(sgn*(per_seed[x][m][i]-per_seed[y][m][i])>0 for i in range(len(SEEDS))) if y in multi else True
   better=((sgn>0 and lo>0) or (sgn<0 and hi<0)) and every;worse=(sgn>0 and hi<0) or (sgn<0 and lo>0)
   c['measures'][m]={'difference':float(point[x][m]-point[y][m]),'ci95':[float(lo),float(hi)],'better_in_every_seed':every,'verdict':'better' if better else ('worse' if worse else 'no clear difference')}
  v=[q['verdict'] for q in c['measures'].values()];c['overall']='better' if v.count('better')>=3 and 'worse' not in v else ('mixed' if 'better' in v else 'not better')
  res['comparisons'].append(c)
 (C.OUT/'compare_fixes.json').write_text(json.dumps(res,indent=1))
 L=['# Overnight fix: final test on the report half (protocol_fixes.json)','',f"{res['n_records']} ECGs, {res['n_patients']} patients; B, Bfix and A28 averaged over 3 seeds; baselines 1 pilot seed.",'',
  '| Measure (better) | '+' | '.join(point)+' | Real |','|---|'+'---|'*(len(point)+1)]
 for m,sgn in C.MEASURES.items():L.append(f"| {m} ({'higher' if sgn>0 else 'lower'}) | "+' | '.join(f"{res['arms'][k][m]['value']:.3f} [{res['arms'][k][m]['ci95'][0]:.3f}, {res['arms'][k][m]['ci95'][1]:.3f}]" for k in point)+f" | {real[m]:.3f} |")
 for c in res['comparisons']:
  L+=['',f"## {c['arm']} vs {c['versus']}: **{c['overall']}**",'','| Measure | Difference [95% CI] | Every seed | Verdict |','|---|---|---|---|']
  for m,q in c['measures'].items():L.append(f"| {m} | {q['difference']:+.3f} [{q['ci95'][0]:+.3f}, {q['ci95'][1]:+.3f}] | {q['better_in_every_seed']} | {q['verdict']} |")
 (C.OUT/'compare_fixes.md').write_text('\n'.join(L)+'\n');print('\n'.join(L))
if __name__=='__main__':main()
