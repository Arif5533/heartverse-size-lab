"""Population prior: draw NEW measurement targets and a NEW rhythm for a request from a statistical model fitted to
all gen_train children, instead of copying one real child (method development; development data only).

Targets. Each request (age, sex, labels) gets a local Gaussian over
    z = [log HR, log PR, log P, log QRS, log QT, QRS axis, T axis, P axis, log(1 + RMSSD)]
(axes as deviations from the local circular mean). It is fitted by weighted moments over gen_train children with
the same label set, weights = Gaussian kernel in log-age (sd 0.15, widened until the effective sample size is
at least 40) x 1 (same sex) or 0.5 (other sex); the fit is local-linear in log-age, so ages at the edge of the
range (1-2 y, 14 y) are not biased toward their older or younger neighbours. If the exact label set has too few children, the 'other findings'
label is ignored; if still too few, only age and sex are used. A draw is one sample from that Gaussian, so no
child's values are reused. With the local frequency of a missing P wave, the P-wave targets are masked.
    mode='gauss'  the local Gaussian (default)
    mode='kde'    smoothed bootstrap: a weighted-random child's z plus N(0, (0.5)^2 x local covariance)
Rhythm. Heart rate and RMSSD come from the same draw (RMSSD through its local empirical quantiles). Beat times: a
breathing-linked sinusoid (0.2-0.4 Hz) plus a slow AR(1) drift, extremes limited to 1.6 SD, scaled to the drawn RMSSD;
PVC/PAC requests get premature beats whose number and coupling ratio are drawn from the POOLED statistics of all
typed premature beats in gen_train (not from any single child), at least two sinus beats apart.

Draws use Cholesky x standard normals (not numpy's multivariate_normal, whose results differ between machines), so
the same seed gives the same requests on the Mac and on the pod. Outputs made before Nov 30 2026 03:40 used the old
sampler: Bstar_pop, Bstar_pop2, Bstar_pop3, Bamp_pop, Bamp_pop_mac.

  from popprior import draw_request  ->  targets dict, beat positions, beat types
"""
import sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common
from common import D,LABELS,read_csv,num
from model import TARGETS
import skeleton as SK
LOCAL_LINEAR=False  # tested Nov 30 2026: local-linear moved toddler heart rate and PR further from real (111 vs 114 bpm; real 116-118), so it is off
LOGK=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms'];AXK=['qrs_axis_deg','t_axis_deg','p_axis_deg']
AMPK=['t_v1_mv','r_v1_mv','s_v1_mv','r_v6_mv','s_v6_mv','t_v5_mv']   # amplitude targets (mV), drawn jointly through their local empirical quantiles
H0=.15;NEFF=40;KDE_BW=.5
# Settings chosen Nov 30 2026 against CLEAN gen_train children only (prior_diag.py):
FIT_CLEAN_ONLY=True       # fit on artifact-free gen_train ECGs: generation asks for clean ECGs, and artifact ECGs distort measurements (e.g. T in V1)
RMSSD_SOURCE='skeleton'   # RMSSD of normal-to-normal intervals from the beat skeleton (premature beats excluded); 'features' = features.py RMSSD
DEFAULT_MODE='copula'     # empirical marginals for every target (Gaussian marginals over-spread intervals and axes by 13-47%)
def reset():
 global _S;_S=None;_CACHE.clear();_CAL.clear()
_S=None
def _nn_rmssd(pos,typ):
 """RMSSD (ms) of normal-to-normal RR intervals from a beat skeleton; intervals touching a premature beat are left out."""
 n=int((pos>=0).sum());p=pos[:n].astype(float)*1000/256;t=typ[:n]
 if n<5:return np.nan
 rr=np.diff(p);ok=(t[:-1]==0)&(t[1:]==0);ok[1:]&=(t[:-2]==0) if n>2 else True   # also drop the pause after a premature beat
 d=np.diff(rr)[ok[:-1]&ok[1:]];return float(np.sqrt(np.mean(d**2))) if len(d)>=3 else np.nan
def _state():
 global _S
 if _S is None:
  rows=read_csv(D/'data/real.csv');feats={r['record_id']:r for r in read_csv(D/'data/real_features.csv')};R=SK.real()
  keep=[i for i,r in enumerate(rows) if r['split']=='gen_train' and feats.get(r['record_id'],{}).get('ok')=='1' and not (FIT_CLEAN_ONLY and R['flag'][i])]
  f=[feats[rows[i]['record_id']] for i in keep];g=lambda k:np.array([num(x.get(k)) for x in f])
  A={'lage':np.log(np.array([float(rows[i]['age']) for i in keep])),'male':np.array([float(rows[i]['male']) for i in keep]),
   'lab':np.array([[rows[i][l]=='1' for l in LABELS] for i in keep]),'logs':np.stack([np.log(g(k)) for k in LOGK],1),'ax':np.stack([g(k) for k in AXK],1),'lrm':np.log1p(g('rmssd_ms') if RMSSD_SOURCE=='features' else np.array([_nn_rmssd(R['pos'][i],R['typ'][i]) for i in keep])),'amp':np.stack([g(k) for k in AMPK],1)}
  # pooled premature-beat statistics from the typed real skeletons (all gen_train children together)
  tr=np.array([r['split']=='gen_train' for r in rows]);pool={1:{'n':[],'c':[]},2:{'n':[],'c':[]}}
  for i in np.where(tr)[0]:
   p=R['pos'][i];t=R['typ'][i];p,t=p[p>=0],t[:int((p>=0).sum())]
   if len(p)<5:continue
   rr=np.diff(p);med=np.median(rr)
   for ty in (1,2):
    j=np.where(t==ty)[0];j=j[j>0]
    if len(j):pool[ty]['n'].append(len(j));pool[ty]['c']+=list(np.clip(rr[j-1]/med,.3,.9))
  _S=(A,{ty:{k:np.array(v) for k,v in d.items()} for ty,d in pool.items()})
 return _S
def _weights(A,lage,male,lab):
 """Label-matched, age-kernel weights with fallbacks; returns weights and the fallback level used."""
 sexw=np.where(A['male']==male,1.,.5);of=LABELS.index('other_findings')
 masks=[(A['lab']==lab).all(1),(np.delete(A['lab'],of,1)==np.delete(lab,of)).all(1),np.ones(len(lage_all:=A['lage']),bool)]
 for level,m in enumerate(masks):
  for h in (H0,2*H0,4*H0):
   w=m*sexw*np.exp(-.5*((A['lage']-lage)/h)**2);s=w.sum()
   if s>0 and s**2/(w**2).sum()>=NEFF:return w/s,level
 return w/max(w.sum(),1e-12),2
def _circ_mean(a,w):
 ok=np.isfinite(a);r=np.radians(a[ok]);return float(np.degrees(np.arctan2((w[ok]*np.sin(r)).sum(),(w[ok]*np.cos(r)).sum())))
def local_model(age,male,lab):
 A,_=_state();w,level=_weights(A,np.log(age),male,np.asarray(lab,bool));cm=[_circ_mean(A['ax'][:,j],w) for j in range(3)]
 dev=np.stack([(A['ax'][:,j]-cm[j]+180)%360-180 for j in range(3)],1);Z=np.c_[A['logs'],dev,A['lrm'],A['amp']]
 full=np.isfinite(Z).all(1)&(w>0);wf=w[full]/w[full].sum();Zf=Z[full]
 if LOCAL_LINEAR:  # local-linear in log-age: removes the bias at the age edges (a 1-year-old's neighbours are all older)
  X=np.c_[np.ones(full.sum()),A['lage'][full]-np.log(age)];XtW=X.T*wf;beta=np.linalg.solve(XtW@X+1e-6*np.eye(2),XtW@Zf);Zf=Zf-X[:,1:]@beta[1:]   # every child's values moved to the requested age
 mu=(wf[:,None]*Zf).sum(0);C=((Zf-mu).T*wf)@(Zf-mu)+1e-6*np.eye(Z.shape[1])
 pmiss=float((w*~np.isfinite(A['logs'][:,1])).sum())   # local share with no measurable P wave
 o=np.argsort(Zf,0);q=[(Zf[o[:,j],j],np.cumsum(wf[o[:,j]])-.5*wf[o[:,j]]) for j in range(Z.shape[1])]   # weighted quantile functions
 return {'mu':mu,'C':C,'cm':cm,'pmiss':pmiss,'Z':Zf,'w':wf,'level':level,'q':q}
def _to_targets(z,cm,drop_p):
 t={k:float(np.exp(z[i])) for i,k in enumerate(LOGK)}
 for j,k in enumerate(AXK):t[k]=float((z[5+j]+cm[j]+180)%360-180)
 for j,k in enumerate(AMPK):t[k]=float(z[9+j])
 if drop_p:t['pr_ms']=t['p_ms']=t['p_axis_deg']=float('nan')
 return t,float(np.expm1(z[8]))
# Rhythm settings, calibrated on gen_train beat timing only (calib_rhythm.py, Nov 30 2026): share of ECGs with any RR < 0.85 x median
# = 9.8% normal / 36% sinus arrhythmia / 18% other (real 7.8 / 39 / 10; first version 18 / 48 / 20).
# First version = {'phi':.5,'w':0.,'w_sa':0.,'f':(.25,.5),'clip':None,'rmssd_empirical':False}.
# Revision 2, Nov 30 2026 (calib_rhythm2.py, CLEAN gen_train normal/SA/other children by age band): breathing rate by age (f_age), limits 1.6/3.0.
# Weighted |real - prior| share of ECGs with any RR < 0.85 x median: 0.044 -> 0.030; toddler normals 17% -> 10% (real 4%).
# Frozen-model setting (Nov 30 2026) = {'phi':.6,'w':.6,'w_sa':.8,'f':(.2,.4),'clip':1.3,'clip_sa':2.0,'rmssd_empirical':True}.
RHYTHM={'phi':.6,'w':.6,'w_sa':.8,'f':(.2,.4),'clip':1.6,'clip_sa':3.0,'rmssd_empirical':True,'f_age':True,'f_spread':.15}   # w = share of breathing-linked variation
# Age-dependent breathing rate (option 'f_age'): median breaths/min by age, approximate values read from the paediatric
# respiratory-rate centile charts of Fleming et al., Lancet 2011;377:1011-18 (values to be checked against the paper).
RESP_AGE=np.array([1,2,3,4,6,8,10,12,14,18.]);RESP_BPM=np.array([35,31,28,26,23,21,20,18,17,16.])
def breath_hz(age):return float(np.interp(np.log(age),np.log(RESP_AGE),RESP_BPM))/60
def rhythm(hr,rmssd,kind,rng,sa=False,age=None):
 """Beat times/types at 256 Hz. kind: None, 'pac' or 'pvc'."""
 _,pool=_state();rr=60000/hr;sd=min(max(rmssd,1.),.25*rr);n=int(2*13*1000/rr)+10;e=np.zeros(n)
 for i in range(1,n):e[i]=RHYTHM['phi']*e[i-1]+rng.standard_normal()*np.sqrt(1-RHYTHM['phi']**2)
 # breathing-linked variation (bounded) + slow drift; rescaled so the RMSSD of the series equals the drawn RMSSD
 w=RHYTHM['w_sa'] if sa else RHYTHM['w'];f=(breath_hz(age)*rng.uniform(1-RHYTHM['f_spread'],1+RHYTHM['f_spread'])) if (RHYTHM.get('f_age') and age) else rng.uniform(*RHYTHM['f']);d=w*np.sqrt(2)*np.sin(2*np.pi*f*np.arange(n)*rr/1000+rng.uniform(0,2*np.pi))+(1-w)*e
 cl=RHYTHM.get('clip_sa',RHYTHM.get('clip')) if sa else RHYTHM.get('clip')
 if cl:d=np.clip(d,-cl*d.std(),cl*d.std())   # real beat-to-beat variation has light tails
 d=d*sd/max(np.sqrt(np.mean(np.diff(d)**2)),1e-6)
 rrs=np.clip(rr+d,.4*rr,2.5*rr);ect=set();ty=None
 if kind:
  ty=2 if kind=='pvc' else 1;k=int(rng.choice(pool[ty]['n'])) if len(pool[ty]['n']) else 1;k=max(1,min(k,6))
  for c in rng.permutation(np.arange(3,max(4,int(10000/rr)))):
   if len(ect)<k and all(abs(c-q)>2 for q in ect):ect.add(int(c))
 beats=[];tq=-1500.+rng.uniform(0,rr);i=0;prev=rr
 while tq<10800:
  if i in ect and beats:
   cpl=min(prev*float(rng.choice(pool[ty]['c']))*rng.uniform(.97,1.03),.84*rr);t_e=beats[-1][0]+cpl;beats.append((t_e,ty))   # always clearly premature (< 0.85 x the basic RR)
   tq=(beats[-2][0]+prev+rrs[i]) if (ty==2 and len(beats)>1) else t_e+rrs[i]*rng.uniform(1.,1.15)   # PVC: compensatory pause; PAC: reset
   prev=rrs[i];i+=1;continue
  beats.append((tq,0));prev=rrs[i];tq+=rrs[i];i+=1
 b=[(int(round(t*256/1000)),y) for t,y in beats if 0<=t<10000][:SK.MAXB]
 return np.array([p for p,_ in b],'int16'),np.array([y for _,y in b],'int8')
_CACHE={}
AMP_CAL=True   # revision 2: apply amp_calib.json when it exists (frozen model used AMP_CAL off)
_CAL=[]
def _amp_cal():
 if not AMP_CAL:return None
 if not _CAL:
  f=HERE/'amp_calib.json';_CAL.append(__import__('json').loads(f.read_text()) if f.exists() else None)
 return _CAL[0]
def draw_request(r,rng,mode=None):
 mode=mode or DEFAULT_MODE
 lab=[r[l]=='1' for l in LABELS];key=(round(float(r['age']),1),r['male'],tuple(lab))
 if key not in _CACHE:_CACHE[key]=local_model(float(r['age']),float(r['male']),lab)
 m=_CACHE[key]
 if mode in ('gauss','copula'):
  z=(m['mu']+np.linalg.cholesky(m['C'])@rng.standard_normal(len(m['mu'])))
  from scipy.stats import norm as _n
  u=np.clip(_n.cdf((z-m['mu'])/np.sqrt(np.diag(m['C']))),.01,.99);dims=range(len(z)) if mode=='copula' else (([8] if RHYTHM.get('rmssd_empirical') else [])+list(range(9,9+len(AMPK))))
  for j in dims:z[j]=np.interp(u[j],m['q'][j][1],m['q'][j][0])   # local empirical marginal, interpolated (no single child's vector)
 else:i=rng.choice(len(m['w']),p=m['w']);z=m['Z'][i]+KDE_BW*(np.linalg.cholesky(m['C'])@rng.standard_normal(len(m['mu'])))
 cal=_amp_cal()
 if cal:   # amplitude calibration (amp_calib.py, gen_train only): shrink the deviation from the local median so that
  bi=[b for *_,b in common.BANDS].index(next(b for lo,hi,b in common.BANDS if lo<=float(r['age'])<hi))   # target spread + model scatter = real spread, and remove the model's bias
  for j,k in enumerate(AMPK):med=float(np.interp(.5,m['q'][9+j][1],m['q'][9+j][0]));z[9+j]=med+cal['shrink'][k][bi]*(z[9+j]-med)-cal['bias'][k][bi]
 z[0]=np.clip(z[0],np.log(35),np.log(240));t,rmssd=_to_targets(z,m['cm'],rng.random()<m['pmiss'])
 kind='pvc' if r['pvc']=='1' else 'pac' if r['pac']=='1' else None
 pos,typ=rhythm(t['heart_rate_bpm'],rmssd,kind,rng,sa=r['sinus_arrhythmia']=='1',age=float(r['age']));return t,pos,typ,m['level']
if __name__=='__main__':
 req=read_csv(common.SETS/'gen_val/requests.csv');rng=np.random.default_rng(0);lv=[];T=[]
 for r in req[:400]:t,p,ty,l=draw_request(r,rng);lv.append(l);T.append(t)
 A,pool=_state();print('fallback levels used (0 exact labels, 1 ignoring other findings, 2 age/sex only):',np.bincount(lv,minlength=3))
 print('pooled premature beats: PAC n',len(pool[1]['c']),'median coupling',np.median(pool[1]['c']).round(2),'| PVC n',len(pool[2]['c']),'median coupling',np.median(pool[2]['c']).round(2),'| beats per ECG PVC',np.bincount(np.clip(pool[2]['n'],0,6))[1:])
 for k in ('heart_rate_bpm','qt_ms','qrs_axis_deg'):print(k,'drawn median',np.nanmedian([t[k] for t in T]).round(1))
