"""Two-level bootstrap and Holm correction (protocol: uncertainty, decision_rule).

arms: {arm: [run_0, run_1, ...]} where each run (one training seed) is a list of generated tables, one per sample.
A measure's value for a run is the mean over its samples; an arm's value is the mean over its runs.
Each bootstrap replicate resamples patients (shared by all arms, so differences are paired) and, within every
multi-seed arm, resamples its runs with replacement. Single-run arms contribute sample-level variance only.

  res = bootstrap(arms, R, I, measures, n_boot=2000, seed=20261129)
  table = compare(res, 'B', ['A28', ...], measure, direction)   # differences, CIs, bootstrap p, Holm
"""
import numpy as np
def arm_value(runs,R,I,idx,m,run_idx=None):
 run_idx=range(len(runs)) if run_idx is None else run_idx
 return float(np.mean([np.mean([m(G,R,I,idx) for G in runs[j]]) for j in run_idx]))
def bootstrap(arms,R,I,measures,n_boot=2000,seed=20261129,log=None):
 pats=np.unique(I['patient']);by_p={p:np.where(I['patient']==p)[0] for p in pats};full=np.arange(len(I['patient']))
 rng=np.random.default_rng(seed)
 point={a:{k:arm_value(runs,R,I,full,m) for k,m in measures.items()} for a,runs in arms.items()}
 per_run={a:{k:[float(np.mean([m(G,R,I,full) for G in run])) for run in runs] for k,m in measures.items()} for a,runs in arms.items()}
 boot={a:{k:np.empty(n_boot) for k in measures} for a in arms}
 for b in range(n_boot):
  idx=np.concatenate([by_p[p] for p in rng.choice(pats,len(pats))])
  for a,runs in arms.items():
   ri=rng.integers(len(runs),size=len(runs)) if len(runs)>1 else [0]
   for k,m in measures.items():boot[a][k][b]=arm_value(runs,R,I,idx,m,ri)
  if log and (b+1)%max(1,n_boot//10)==0:log(f'bootstrap {b+1}/{n_boot}')
 return {'point':point,'per_run':per_run,'boot':boot,'n_boot':n_boot,'n_patients':len(pats),'n_records':len(full)}
def holm(pvals):
 order=np.argsort(pvals);adj=np.empty(len(pvals));run=0.
 for r,i in enumerate(order):run=max(run,min(1.,(len(pvals)-r)*pvals[i]));adj[i]=run
 return adj
def compare(res,arm,others,measure,direction,alpha=.05,adjust=True):
 """direction: -1 lower is better. Returns one row per comparison with the B-minus-other difference."""
 rows=[]
 for o in others:
  d=res['boot'][arm][measure]-res['boot'][o][measure];pt=res['point'][arm][measure]-res['point'][o][measure]
  p=min(1.,2*min((np.sum(d<=0)+1)/(len(d)+1),(np.sum(d>=0)+1)/(len(d)+1)))
  rows.append({'arm':arm,'versus':o,'measure':measure,'difference':float(pt),'ci95':[float(np.percentile(d,2.5)),float(np.percentile(d,97.5))],'p_boot':float(p),
   'favours':arm if direction*pt>0 else o})
 adj=holm([r['p_boot'] for r in rows]) if adjust else [r['p_boot'] for r in rows]
 for r,a in zip(rows,adj):
  r['p_holm' if adjust else 'p']=float(a)
  r['verdict']=('better' if r['favours']==arm else 'worse') if a<alpha else 'no clear difference'
 return rows
