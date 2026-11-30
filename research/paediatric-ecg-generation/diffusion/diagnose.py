"""Where does each generator go wrong? Diagnostic breakdown (descriptive, not part of any pass/fail rule).

For each run: the five primary measures (compare.py) within each age band and rhythm group, plus the median
centile of every Stage 1 feature for normal requests by age band (0.5 = matches real children of that age).
Real gen_val ECGs are shown alongside as the reference.

  python3 diagnose.py NAME=runs/<dir> [NAME=runs/<dir> ...]   -> results/diagnose.md
"""
import sys
from pathlib import Path
import numpy as np
import compare as C
BANDS=[(1,3,'1-2 y'),(3,6,'3-5 y'),(6,10,'6-9 y'),(10,15,'10-14 y')]
RHYTHMS=['normal','sinus_tachycardia','sinus_bradycardia','pac','pvc']
def fmt(v):return '-' if v is None or not np.isfinite(v) else f'{v:.3f}'
def safe(d,idx,src):
 out={}
 for m in C.MEASURES:
  try:out[m]=C.measures(d,idx,src)[m]
  except Exception:out[m]=np.nan
 return out
def main():
 runs=dict(a.split('=',1) for a in sys.argv[1:]);D={k:C.load(v) for k,v in runs.items()};ref=next(iter(D.values()))
 import csv
 rows=list(csv.DictReader((C.ROOT/next(iter(runs.values()))/'eval/records.csv').open()))
 lab={r2:np.array([r[r2]=='1' for r in rows]) for r2 in RHYTHMS}
 L=['# Diagnostic breakdown: where each generator differs from real children','',
  'Descriptive only; small groups are noisy (counts shown). Lower is better except rate_rhythm_adherence.','']
 for name,(grp,sel) in {**{f'Age {b[2]}':('age',(ref['age']>=b[0])&(ref['age']<b[1])) for b in BANDS}}.items():
  idx=np.where(sel)[0];L+=[f'## {name} (n = {len(idx)})','','| Measure | '+' | '.join(D)+' | Real |','|---|'+'---|'*(len(D)+1)]
  vals={k:safe(d,idx,'gen') for k,d in D.items()};real=safe(ref,idx,'real')
  for m in C.MEASURES:L.append(f'| {m} | '+' | '.join(fmt(vals[k][m]) for k in D)+f' | {fmt(real[m])} |')
  L.append('')
 L+=['## Rhythm requests: early-beat scan (share with at least one premature A-like / V-like beat)','','| Rhythm (n) | '+' | '.join(D)+' | Real |','|---|'+'---|'*(len(D)+1)]
 for r2 in RHYTHMS:
  idx=np.where(lab[r2])[0]
  def share(d,src,kind):
   ok=d[src+'_ok'][idx]==1;return np.mean(d[f'{src}_{kind}'][idx][ok]>0) if ok.any() else np.nan
  L.append(f'| {r2} ({len(idx)}) | '+' | '.join(f"A {fmt(share(d,'gen','a_like'))} / V {fmt(share(d,'gen','v_like'))}" for d in D.values())+f" | A {fmt(share(ref,'real','a_like'))} / V {fmt(share(ref,'real','v_like'))} |")
 L+=['','## Normal requests: median centile of each feature by age band (0.5 = like real children)','']
 for b in BANDS:
  idx=np.where((ref['age']>=b[0])&(ref['age']<b[1])&ref['normal'])[0]
  L+=[f'### {b[2]} (n = {len(idx)})','','| Feature | '+' | '.join(D)+' | Real |','|---|'+'---|'*(len(D)+1)]
  for j,f in enumerate(C.FEATS):
   L.append(f'| {f} | '+' | '.join(fmt(np.nanmedian(d["gen_cent"][idx,j])) if len(idx) else '-' for d in D.values())+f' | {fmt(np.nanmedian(ref["real_cent"][idx,j])) if len(idx) else "-"} |')
  L.append('')
 out=C.ROOT/'results/diagnose.md';out.parent.mkdir(exist_ok=True);out.write_text('\n'.join(L)+'\n');print('\n'.join(L[:40]))
if __name__=='__main__':main()
