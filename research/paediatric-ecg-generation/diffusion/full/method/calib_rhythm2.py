"""Rhythm prior vs real beat timing, per age band, CLEAN gen_train normal children (skeleton level).
Also checks on gen_val that skeleton-level 'any RR < 0.85 x median' tracks the ectopy scan on real ECGs.  /usr/bin/python3 calib_rhythm2.py"""
import sys,numpy as np
sys.path.insert(0,'..');import common,skeleton as SK,popprior as PP
from common import D,read_csv,num,OUT
rows=read_csv(D/'data/real.csv');R=SK.real();BANDS=[(lo,hi,b) for lo,hi,b in common.BANDS]
def short(p):
 p=p[p>=0].astype(float)
 if len(p)<5:return np.nan
 rr=np.diff(p);return float((rr/np.median(rr)<.85).any())
band=lambda a:next(b for lo,hi,b in BANDS if lo<=a<hi)
isn=lambda r:r['normal']=='1' and r['pvc']!='1' and r['pac']!='1'
grp={'normal':isn,'SA':lambda r:r['sinus_arrhythmia']=='1' and r['pvc']!='1' and r['pac']!='1','other':lambda r:r['normal']!='1' and r['sinus_arrhythmia']!='1' and r['pvc']!='1' and r['pac']!='1'}
# 1) gen_val check: skeleton short vs ectopy scan, clean normal
ri={r['record_id']:i for i,r in enumerate(rows)};Rv={r['id']:r for r in read_csv(OUT/'gen_val/real/real.csv')};req=read_csv(common.SETS/'gen_val/requests.csv')
sv=[];ev=[]
for q in req:
 i=ri[q['record_id']];e=Rv[q['request_id']]
 if isn(q) and not R['flag'][i] and num(e.get('ect_ok'))==1:sv.append(short(R['pos'][i]));ev.append(float(num(e['ect_a_like'])+num(e['ect_v_like'])>0))
print('gen_val clean normal: skeleton short',round(np.nanmean(sv),3),'ectopy scan',round(np.mean(ev),3),'n',len(sv))
def table(setting=None,n=None):
 if setting:PP.RHYTHM.update(setting)
 PP.reset();res={}
 for g,c in grp.items():
  for _,_,b in BANDS:
   ix=[i for i,r in enumerate(rows) if r['split']=='gen_train' and not R['flag'][i] and c(r) and band(float(r['age']))==b]
   real=np.nanmean([short(R['pos'][i]) for i in ix]);rng=np.random.default_rng(1);sub=ix[:n] if n else ix
   pri=np.nanmean([short(PP.draw_request(rows[i],rng)[1]) for _ in range(2) for i in sub]);res[(g,b)]=(real,pri,len(ix))
 return res
base=dict(PP.RHYTHM)
r0=table()
print('\nCURRENT prior (clean gen_train): group band  real  prior  n')
for (g,b),(re,pr,n) in r0.items():print(f'  {g:7s} {b:6s} {re:.3f} {pr:.3f} {n}')
import sys as _s
cands=[(f'age breathing .15, clip {c}/{cs}',dict(f_age=True,f_spread=.15,clip=c,clip_sa=cs)) for c,cs in ((1.45,2.5),(1.6,3.0),(1.45,3.0))]
for name,c in cands:
 PP.RHYTHM.clear();PP.RHYTHM.update(base);r=table(c);err=sum(abs(re-pr)*np.sqrt(n) for re,pr,n in r.values())/sum(np.sqrt(n) for *_,n in r.values())
 print(f'\n{name}: weighted |real-prior| {err:.3f}  (current {sum(abs(re-pr)*np.sqrt(n) for re,pr,n in r0.values())/sum(np.sqrt(n) for *_,n in r0.values()):.3f})')
 for (g,b),(re,pr,n) in r.items():print(f'  {g:7s} {b:6s} {re:.3f} {pr:.3f}')
