"""Calibrate the population prior's rhythm generator against real gen_train beat timing (skeleton level; no ECG
generation). Compares candidate settings with real children on the share of ECGs with any RR < 0.85 x median, any
RR > 1.2 x median, RR sd/median (median, p90), RMSSD/SD and lag-1 correlation.   /usr/bin/python3 calib_rhythm.py"""
import sys,numpy as np
sys.path.insert(0,'..');import common,skeleton as SK,popprior as PP
from common import D,read_csv
rows=read_csv(D/'data/real.csv');R=SK.real()
def stats(pos):
 p=pos[pos>=0].astype(float);rr=np.diff(p)/256*1000
 if len(rr)<6:return None
 med=np.median(rr);sd=rr.std();rm=np.sqrt(np.mean(np.diff(rr)**2));return sd/med,np.nan if sd==0 else rm/sd,rr.min()/med,rr.max()/med,np.nan if sd==0 else np.corrcoef(rr[:-1],rr[1:])[0,1]
def summ(S):S=np.array([s for s in S if s is not None]);return [np.mean(S[:,2]<.85),np.mean(S[:,3]>1.2),np.median(S[:,0]),np.percentile(S[:,0],90),np.nanmedian(S[:,1]),np.nanmedian(S[:,4])]
G={'normal':lambda r:r['normal']=='1' and r['pvc']!='1' and r['pac']!='1','sinus arrhythmia':lambda r:r['sinus_arrhythmia']=='1' and r['pvc']!='1' and r['pac']!='1','other':lambda r:r['normal']!='1' and r['sinus_arrhythmia']!='1' and r['pvc']!='1' and r['pac']!='1'}
idx={g:[i for i,r in enumerate(rows) if r['split']=='gen_train' and c(r)] for g,c in G.items()}
real={g:summ([stats(R['pos'][i]) for i in ix]) for g,ix in idx.items()}
hdr='early<.85  late>1.2  sd/med  p90    RMSSD/SD  lag1'
for g in G:print(f"REAL {g:18s}",' '.join(f'{v:7.3f}' for v in real[g]))
print()
cands=[(f'f {f} w {w}/{ws} clip {cl}',dict(phi=.6,w=w,w_sa=ws,f=f,clip=cl,rmssd_empirical=True,mode='gauss')) for f in ((.2,.4),) for w,ws in ((.6,.8),(.7,.85)) for cl in (1.3,1.6,2.0)]
for name,c in cands:
 mode=c.pop('mode');PP.RHYTHM.update(c);tot=0;line=[]
 for g in G:
  rng=np.random.default_rng(0);s=summ([stats(PP.draw_request(rows[i],rng,mode)[1]) for i in idx[g][:500]]);line.append(s);tot+=abs(s[0]-real[g][0])+abs(s[1]-real[g][1])+abs(s[3]-real[g][3])
 print(f"{name:30s} mismatch {tot:.3f}");[print(f"   {g:18s}",' '.join(f'{v:7.3f}' for v in s)) for g,s in zip(G,line)]
