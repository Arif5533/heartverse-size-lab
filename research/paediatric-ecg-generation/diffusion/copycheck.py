"""Waveform-level copying check (secondary check in protocol_seeds.json).

For a run, take the 100 generated ECGs closest to training data in feature space (gen_nn_dist) plus 100 random ones.
For each, find the most similar training ECG (all 8,532 gen_train records) by the best time-shifted Pearson
correlation, averaged over leads II, V1 and V5 (10 s, 256 Hz, circular shift). Reference: the same score for 200
random real gen_val ECGs, which come from different patients than the training set and so cannot be copies.
A generated ECG is flagged if its score exceeds the highest reference score.

  python3 copycheck.py runs/B [runs/A28_s1 ...]   -> <run>/eval/copycheck.json, <run>/eval/copycheck_top.png
"""
from pathlib import Path
import csv,json,sys
import numpy as np
from scipy.signal import resample_poly
ROOT=Path(__file__).resolve().parent
LEADS8=['I','II','V1','V2','V3','V4','V5','V6'];USE=[1,2,6]  # II, V1, V5 within the 8-lead layout
def z(x):x=x-x.mean(-1,keepdims=True);return x/(x.std(-1,keepdims=True)+1e-8)
def prep_train():
 rows=list(csv.DictReader((ROOT/'data/real.csv').open()));X=np.load(ROOT/'data/real.npz')['x']
 tr=np.array([r['split']=='gen_train' for r in rows]);va=np.array([r['split']=='gen_val' for r in rows])
 T=z(X[tr][:,USE].astype('float32'));F=np.fft.rfft(T,axis=-1).astype('complex64')
 return rows,X,tr,va,T.shape[-1],F
def best_match(q,F,n):
 """q: (3, n) z-scored. Returns (best score over training, index)."""
 Q=np.fft.rfft(q,axis=-1).astype('complex64')
 cc=np.fft.irfft(np.conj(F)*Q[None],n=n,axis=-1).astype('float32')/n   # (N,3,n) circular Pearson per lead and shift
 s=cc.mean(1).max(-1);i=int(np.argmax(s));return float(s[i]),i
def main():
 rows,X,tr,va,n,F=prep_train();tri=np.where(tr)[0];rng=np.random.default_rng(20261117)
 vai=np.where(va)[0];ref_idx=rng.choice(vai,200,replace=False)
 cache=ROOT/'results/copycheck_reference.json'
 if cache.exists():ref=json.loads(cache.read_text())
 else:
  ref=[best_match(z(X[i][USE].astype('float32')),F,n)[0] for i in ref_idx];cache.parent.mkdir(exist_ok=True);cache.write_text(json.dumps(ref))
 thr=max(ref);print(f'reference (real gen_val vs training): median {np.median(ref):.3f}, p99 {np.percentile(ref,99):.3f}, max {thr:.3f}')
 for run in sys.argv[1:]:
  ev=ROOT/run/'eval';G=np.load(next(ev.glob('generated_n1004_*.npy'))).astype('float32')
  rec=list(csv.DictReader((ev/'records.csv').open()));d=np.array([float(r['gen_nn_dist']) if r['gen_nn_dist'] else np.inf for r in rec])
  pick=list(np.argsort(d)[:100])+[int(i) for i in rng.choice(len(rec),100,replace=False)]
  g8=resample_poly(G[:,[0,1,6,7,8,9,10,11]],64,125,axis=-1)[...,:n]  # 12-lead 500 Hz -> 8-lead 256 Hz, as the training data
  scores=[];matches=[]
  for i in pick:s,j=best_match(z(g8[i][USE]),F,n);scores.append(s);matches.append(int(tri[j]))
  scores=np.array(scores);flag=scores>thr
  res={'run':run,'n_checked':len(pick),'closest100_median':float(np.median(scores[:100])),'random100_median':float(np.median(scores[100:])),
   'max':float(scores.max()),'reference_max':thr,'reference_median':float(np.median(ref)),'n_flagged_above_reference_max':int(flag.sum()),
   'top5':[{'gen_val_index':int(pick[k]),'score':float(scores[k]),'training_record':rows[matches[k]]['record_id']} for k in np.argsort(-scores)[:5]]}
  (ev/'copycheck.json').write_text(json.dumps(res,indent=1));print(json.dumps({k:v for k,v in res.items() if k!='top5'}))
  import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
  fig,ax=plt.subplots(3,1,figsize=(10,6),sharex=True);k=int(np.argmax(scores));q=z(g8[pick[k]][USE]);t=z(X[matches[k]][USE].astype('float32'))
  cc=np.fft.irfft(np.conj(np.fft.rfft(t,axis=-1))*np.fft.rfft(q,axis=-1),n=n,axis=-1).mean(0);sh=int(np.argmax(cc))
  for li,a in enumerate(ax):a.plot(np.arange(n)/256,q[li],lw=.8,label='generated');a.plot(np.arange(n)/256,np.roll(t[li],sh),lw=.8,alpha=.7,label='closest training ECG (shifted)');a.set_ylabel(['II','V1','V5'][li])
  ax[0].set_title(f'{run}: most similar generated/training pair, score {scores[k]:.3f} (real reference max {thr:.3f})',fontsize=9);ax[0].legend(fontsize=7,loc='upper right');ax[-1].set_xlabel('s (z-scored)')
  fig.tight_layout();fig.savefig(ev/'copycheck_top.png',dpi=120);plt.close(fig)
if __name__=='__main__':main()
