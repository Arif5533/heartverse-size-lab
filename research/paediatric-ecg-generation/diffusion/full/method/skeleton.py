"""Artifact flag and rhythm skeleton for the improved models (method development; development data only).

Artifact rule (one fixed rule for training, generation and scoring): an ECG is flagged if any of its 8 independent
leads exceeds 5 mV in absolute value (256 Hz, after Stage 1 cleaning). Flagged ECGs stay in training with the flag
as an input; generation asks for flag = 0.

Rhythm skeleton: 4 extra input channels of length 2,560 (256 Hz):
  0-2  a Gaussian bump (sd 3 samples, ~12 ms) at each R peak, one channel per beat type: normal, PAC, PVC
  3    the artifact flag, constant over time
Real ECGs (training): R peaks from neurokit2 on the largest of leads II, I, V5. Beat types are heuristic (ZZU has
no beat annotations): a premature beat (RR before it < 0.85 x the ECG's median RR) is PVC if the ECG carries the
PVC label and its QRS correlates < 0.85 with the ECG's median normal beat; otherwise PAC if the ECG carries the PAC
label; every other beat is normal.
Generation, developmental source: heart rate from the Stage 1 target draw, RMSSD from the Stage 1 profile
(upper quartile for sinus-arrhythmia requests), AR(1) RR series and PAC/PVC placement with coupling intervals and
pauses exactly as in the Stage 2 simulator. Generation, donor source (controls): the skeleton of a random real
gen_train ECG of the same age band, sex and label set.

  /usr/bin/python3 skeleton.py build    -> method/skeleton_real.npz (flags, beat positions/types, robust lead scale)
"""
import sys,json
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import common
from common import D,EXP,read_csv,LABELS
FS=256;N=2560;MAXB=56;ART_MV=5.;SIGMA=3.
_T=np.arange(N,dtype='float32')
def render(pos,typ,flag=0.):
 """pos (beats,) sample indices, typ (beats,) in {0 normal, 1 PAC, 2 PVC} -> (4, 2560) float32."""
 s=np.zeros((4,N),'float32')
 for p,t in zip(pos,typ):
  if p>=0:s[int(t)]+=np.exp(-.5*((_T-p)/SIGMA)**2)
 s[3]=flag;return s
def _one(args):
 x,pvc,pac=args;import neurokit2 as nk,warnings;warnings.filterwarnings('ignore')
 x=x.astype('float32');pos=np.full(MAXB,-1,'int16');typ=np.zeros(MAXB,'int8');flag=bool(np.abs(x).max()>ART_MV)
 try:
  lead=max((1,0,6),key=lambda j:np.ptp(x[j]));pk=np.asarray(nk.ecg_peaks(x[lead],sampling_rate=FS)[1]['ECG_R_Peaks'])[:MAXB]
  if len(pk)>=4:
   rr=np.diff(pk);med=np.median(rr);prem=np.r_[False,rr/med<.85];W=15;sc=np.sqrt((x**2).mean(1,keepdims=True))+1e-6
   seg=[(x[:,p-W:p+W]/sc).ravel() if p-W>=0 and p+W<N else None for p in pk]
   norm=[s for s,pr in zip(seg,prem) if s is not None and not pr]
   tmpl=np.median(norm,0) if len(norm)>=2 else None
   for i,(s,pr) in enumerate(zip(seg,prem)):
    if not pr:continue
    c=np.corrcoef(s,tmpl)[0,1] if (s is not None and tmpl is not None) else 1.
    if pvc and c<.85:typ[i]=2
    elif pac:typ[i]=1
  pos[:len(pk)]=pk
 except Exception:pass
 return pos,typ,flag
def build_sim():
 from multiprocessing import Pool
 rows=read_csv(D/'data/sim.csv');X=np.load(D/'data/sim.npz')['x']
 with Pool(8) as p:res=p.map(_one,[(X[i],r['pvc']=='1',r['pac']=='1') for i,r in enumerate(rows)],chunksize=32)
 pos=np.stack([r[0] for r in res]);typ=np.stack([r[1] for r in res]);flag=np.array([r[2] for r in res]);np.savez(HERE/'skeleton_sim.npz',pos=pos,typ=typ,flag=flag)
 pv=np.array([r['pvc']=='1' for r in rows]);pa=np.array([r['pac']=='1' for r in rows])
 print('simulator ECGs',len(rows),'flagged',int(flag.sum()),'PVC with typed PVC beat',round(float((typ==2).any(1)[pv].mean()),3),'PAC with typed PAC beat',round(float((typ==1).any(1)[pa&~pv].mean()),3))
def build():
 from multiprocessing import Pool
 rows=read_csv(D/'data/real.csv');X=np.load(D/'data/real.npz')['x']
 args=[(X[i],r['pvc']=='1',r['pac']=='1') for i,r in enumerate(rows)]
 with Pool(8) as p:res=p.map(_one,args,chunksize=32)
 pos=np.stack([r[0] for r in res]);typ=np.stack([r[1] for r in res]);flag=np.array([r[2] for r in res]);tr=np.array([r['split']=='gen_train' for r in rows])
 clean=tr&~flag;scale=np.sqrt((X[clean].astype('float32')**2).mean((0,2)))   # robust per-lead RMS: artifact-free gen_train only
 np.savez(HERE/'skeleton_real.npz',pos=pos,typ=typ,flag=flag,scale=scale.astype('float32'))
 nb=(pos>=0).sum(1);pv=np.array([r['pvc']=='1' for r in rows]);pa=np.array([r['pac']=='1' for r in rows]);old=np.array(json.loads((D/'data/protocol.json').read_text())['lead_rms_mv_gen_train'])
 print(json.dumps({'records':len(rows),'artifact_flag_share':{'gen_train':float(flag[tr].mean()),'gen_val':float(flag[~tr].mean())},'no_peaks_found':int((nb<4).sum()),'median_beats':float(np.median(nb)),
  'pvc_labelled_with_typed_PVC_beat':float(((typ==2).any(1))[pv].mean()),'pac_labelled_with_typed_PAC_beat':float(((typ==1).any(1))[pa&~pv].mean()),
  'lead_scale_old_vs_robust':[[round(float(a),3),round(float(b),3)] for a,b in zip(old,scale)]},indent=1))
_REAL=None
def real():
 global _REAL
 if _REAL is None:z=np.load(HERE/'skeleton_real.npz');_REAL={k:z[k] for k in z.files}
 return _REAL
def developmental(age,male,labels,hr,rng):
 """Beat times/types from the developmental rhythm model (Stage 1 profiles + Stage 2 simulator rules)."""
 sys.path.insert(0,str(EXP/'vcg-simulator'));from simulate import value
 lab=dict(zip(LABELS,labels));u=rng.uniform(.75,.98) if lab['sinus_arrhythmia']>0 else rng.uniform(.05,.75) if lab['normal']>0 else rng.uniform(.05,.95)
 rr=60000/hr;sd=min(value('rmssd_ms',age,male,u),.25*rr);n=int(2*13*1000/rr)+10;e=np.zeros(n)
 for i in range(1,n):e[i]=.5*e[i-1]+rng.standard_normal()*np.sqrt(.75)
 rrs=rr+sd*e;kind='pvc' if lab['pvc']>0 else 'pac' if lab['pac']>0 else None;ect=set()
 if kind:
  k=rng.integers(1,4)
  for c in rng.permutation(np.arange(3,max(4,int(10000/rr)))):
   if len(ect)<k and all(abs(c-q)>2 for q in ect):ect.add(int(c))
 beats=[];tq=-1500.+rng.uniform(0,rr);i=0;prev=rr
 while tq<10800:
  if i in ect and beats:
   if kind=='pac':t_e=beats[-1][0]+prev*rng.uniform(.55,.8);beats.append((t_e,1));tq=t_e+rrs[i]*rng.uniform(1.,1.15)
   else:
    t_e=beats[-1][0]+prev*rng.uniform(.5,.75);beats.append((t_e,2));tq=(beats[-2][0]+prev+rrs[i]) if len(beats)>1 else t_e+rr
   prev=rrs[i];i+=1;continue
  beats.append((tq,0));prev=rrs[i];tq+=rrs[i];i+=1
 b=[(int(round(t*FS/1000)),ty) for t,ty in beats if 0<=t<10000][:MAXB]
 return np.array([p for p,_ in b],'int16'),np.array([t for _,t in b],'int8')
_DON=None
def donor_index():
 """gen_train record indices by (band, sex, label set) and by (band, sex), for donor skeletons/targets."""
 global _DON
 if _DON is None:
  rows=read_csv(D/'data/real.csv');R=real();full,bs={},{}
  for i,r in enumerate(rows):
   if r['split']!='gen_train' or (R['pos'][i]>=0).sum()<4:continue
   k=(common.band(float(r['age'])),str(int(float(r['male']))),tuple(str(int(float(r[l]))) for l in LABELS));full.setdefault(k,[]).append(i);bs.setdefault(k[:2],[]).append(i)
  _DON=(full,bs)
 return _DON
def donor(req_row,rng):
 full,bs=donor_index();k=(common.band(float(req_row['age'])),str(int(float(req_row['male']))),tuple(str(int(float(req_row[l]))) for l in LABELS))
 c=full.get(k) or bs[k[:2]];R=real();want=2 if req_row['pvc']=='1' else 1 if req_row['pac']=='1' else None
 if want:  # a PVC/PAC request needs a donor whose 10 s actually contain such a beat (when one exists)
  c2=[i for i in c if (R['typ'][i]==want).any()] or [i for i in bs[k[:2]] if (R['typ'][i]==want).any()];c=c2 or c
 return int(c[int(rng.integers(len(c)))])
if __name__=='__main__' and sys.argv[1:]==['build']:build()
if __name__=='__main__' and sys.argv[1:]==['build-sim']:build_sim()
