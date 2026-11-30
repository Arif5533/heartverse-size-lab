"""Prior-level check (no ECG generation): population-prior draws vs real gen_train children, by age band.
Reports, for clean real training children vs prior draws (3 per gen_val request): median shift (in real IQRs) and
spread ratio for every target, positive-T-in-V1 share, and the share of requests whose rhythm has an early beat.
Tuning uses gen_train only; gen_val real values are printed as an outside check.
  /usr/bin/python3 prior_diag.py"""
import sys,numpy as np
sys.path.insert(0,'..');import common,skeleton as SK,popprior as PP
from common import D,OUT,SETS,read_csv,num
req=read_csv(SETS/'gen_val/requests.csv');B=('1-2','3-5','6-9','10-14');band=np.array([r['band'] for r in req])
rows=read_csv(D/'data/real.csv');feats={r['record_id']:r for r in read_csv(D/'data/real_features.csv')};R=SK.real()
tr=[(i,r) for i,r in enumerate(rows) if r['split']=='gen_train' and feats.get(r['record_id'],{}).get('ok')=='1' and not R['flag'][i]]
tb=np.array([common.band(float(r['age'])) for _,r in tr]);K=PP.LOGK+['qrs_axis_deg','t_axis_deg']+PP.AMPK
TR={k:np.array([num(feats[r['record_id']].get(k)) for _,r in tr]) for k in K}
V={r['id']:r for r in read_csv(OUT/'gen_val/real/real.csv')};VAL={k:np.array([num(V[r['request_id']].get('f1_'+k)) for r in req]) for k in K}
iqr=lambda v:np.subtract(*np.nanpercentile(v,[75,25]))
def early(pos):
 p=pos[pos>=0].astype(float);rr=np.diff(p);return len(rr)>4 and rr.min()/np.median(rr)<.85
grp=lambda r:'pvc/pac' if (r['pvc']=='1' or r['pac']=='1') else 'sa' if r['sinus_arrhythmia']=='1' else 'normal' if r['normal']=='1' else 'other'
real_early={g:np.mean([early(R['pos'][i]) for i,r in tr if grp(r)==g]) for g in ('normal','sa','other')}
def run(name,**opt):
 for k,v in opt.items():
  if k in ('FIT_CLEAN_ONLY','RMSSD_SOURCE'):setattr(PP,k,v)
  else:PP.RHYTHM[k]=v
 PP.reset();rng=np.random.default_rng(5);T=[];E={g:[] for g in real_early};bd=[]
 for rep_ in range(3):
  for r in req:
   t,p,ty,l=PP.draw_request(r,rng);T.append(t);bd.append(r['band'])
   if grp(r) in E:E[grp(r)].append(early(p))
 bd=np.array(bd);sh=[];sp=[];amp_sp=[]
 for k in K:
  d=np.array([t[k] for t in T])
  for b in B:
   a,c=d[bd==b],TR[k][tb==b];sh.append(abs(np.nanmedian(a)-np.nanmedian(c))/iqr(c));sp.append(iqr(a)/iqr(c))
   if k in PP.AMPK:amp_sp.append(iqr(a)/iqr(c))
 t=np.array([x['t_v1_mv'] for x in T])
 print(f"{name:34s} mean |shift| {np.mean(sh):.3f} | spread ratio all {np.mean(sp):.2f}, amplitudes {np.mean(amp_sp):.2f} | T V1 positive "+'/'.join(f'{np.mean(t[bd==b]>.05):.2f}' for b in B)
  +" | early-beat share normal/SA/other "+'/'.join(f'{np.mean(E[g]):.3f}' for g in ('normal','sa','other')))
print('REAL clean training children'.ljust(34),'T V1 positive','/'.join(f'{np.nanmean(TR["t_v1_mv"][tb==b]>.05):.2f}' for b in B),'| early-beat share normal/SA/other','/'.join(f'{real_early[g]:.3f}' for g in ('normal','sa','other')))
print('real gen_val (outside check)'.ljust(34),'T V1 positive','/'.join(f'{np.nanmean(VAL["t_v1_mv"][band==b]>.05):.2f}' for b in B))
run('previous settings',FIT_CLEAN_ONLY=False,RMSSD_SOURCE='features',clip=1.6,clip_sa=1.6);PP.DEFAULT_MODE='gauss';run('  (Gaussian marginals, clean fit)',FIT_CLEAN_ONLY=True,RMSSD_SOURCE='skeleton',clip=1.3,clip_sa=2.0);PP.DEFAULT_MODE='copula';run('NEW defaults',FIT_CLEAN_ONLY=True,RMSSD_SOURCE='skeleton',clip=1.3,clip_sa=2.0)
print()
x8=np.load(SETS/'gen_val/real8.npy').astype('float32');vclean=np.abs(x8).max((1,2))<=5
allt=[(i,r) for i,r in enumerate(rows) if r['split']=='gen_train' and feats.get(r['record_id'],{}).get('ok')=='1'];ab=np.array([common.band(float(r['age'])) for _,r in allt]);af=np.array([bool(R['flag'][i]) for i,_ in allt]);at=np.array([num(feats[r['record_id']].get('t_v1_mv')) for _,r in allt])
print('Positive T in V1 by band   | training clean:','/'.join(f'{np.nanmean(at[(ab==b)&~af]>.05):.2f}' for b in B),'| training WITH artifacts:','/'.join(f'{np.nanmean(at[(ab==b)&af]>.05):.2f}' for b in B),'| val clean:','/'.join(f'{np.nanmean(VAL["t_v1_mv"][(band==b)&vclean]>.05):.2f}' for b in B),'| val with artifacts:','/'.join(f'{np.nanmean(VAL["t_v1_mv"][(band==b)&~vclean]>.05):.2f}' for b in B))
def spread(name,**opt):
 for k,v in opt.items():setattr(PP,k,v)
 PP.reset();rng=np.random.default_rng(5);T=[];bd=[]
 for rep_ in range(3):
  for r in req:T.append(PP.draw_request(r,rng)[0]);bd.append(r['band'])
 bd=np.array(bd);print(name.ljust(26),' '.join(f"{k.split('_')[0][:3]}{k.split('_')[1][:2]} {np.mean([iqr(np.array([t[k] for t in T])[bd==b])/iqr(TR[k][tb==b]) for b in B]):.2f}" for k in K),'| mean |shift|',round(float(np.mean([abs(np.nanmedian(np.array([t[k] for t in T])[bd==b])-np.nanmedian(TR[k][tb==b]))/iqr(TR[k][tb==b]) for k in K for b in B])),3))
PP.FIT_CLEAN_ONLY=True;PP.RMSSD_SOURCE='skeleton'
print('Spread ratio per target (prior draws / clean real training), averaged over age bands:')
spread('NEW defaults',H0=.15,LOCAL_LINEAR=False)
