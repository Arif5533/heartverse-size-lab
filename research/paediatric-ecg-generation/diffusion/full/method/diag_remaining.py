"""Exploratory: where do the remaining gaps come from (prior draws vs model output)? Development data, frozen model.
  /usr/bin/python3 diag_remaining.py
"""
import sys,json
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M
from common import OUT,SETS,read_csv,num,TARGET_SEEDS
import popprior as PP
B=[b for _,_,b in common.BANDS];AK=['t_v1_mv','r_v1_mv','s_v1_mv','r_v6_mv','s_v6_mv','t_v5_mv']
req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);ids=[r['request_id'] for r in req];n=len(req)
x8=np.load(SETS/'gen_val/real8.npy');clean=np.abs(x8).max((1,2))<=5
Rb={r['id']:r for r in read_csv(OUT/'gen_val/real/real.csv')};col=lambda T,k:np.array([num(T[i].get(k)) for i in ids]);iqr=lambda v:np.subtract(*np.nanpercentile(v,[75,25]))
out=OUT/'gen_val_pod1/Bamp_pop4';nm=I['normal']
def skel_early(p):
 p=p[p>=0].astype(float)
 if len(p)<5:return False
 rr=np.diff(p);return bool((rr/np.median(rr)<.85).any())
TG=[];SE=[];NB=[]
for k in range(3):
 PP.reset();rng=np.random.default_rng(TARGET_SEEDS[k]+31);T=[];se=[];nb=[]
 for r in req:t,p,ty,l=PP.draw_request(r,rng);T.append(t);se.append(skel_early(p));nb.append(int((p>=0).sum()))
 TG.append(T);SE.append(np.array(se));NB.append(np.array(nb))
real_early=col(Rb,'ect_a_like')+col(Rb,'ect_v_like')>0;rok=col(Rb,'ect_ok')==1
print('REAL normal clean early (ect_ok only):',round(float(real_early[nm&clean&rok].mean()),3),'| all real normal:',round(float(real_early[nm&rok].mean()),3))
for k in range(3):
 G={r['id']:r for r in read_csv(out/f's0_k{k}.csv')};ge=col(G,'ect_a_like')+col(G,'ect_v_like')>0;gok=col(G,'ect_ok')==1;m=nm&gok
 se=SE[k];print(f'k{k}: gen early {ge[m].mean():.3f} | prior skeleton has short RR {se[m].mean():.3f} | gen early when skeleton regular {ge[m&~se].mean():.3f} | when skeleton short {ge[m&se].mean():.3f}',
  '| by band',[round(float(ge[m&(I["band"]==b)].mean()),3) for b in B],'real clean by band',[round(float(real_early[nm&clean&rok&(I["band"]==b)].mean()),3) for b in B])
 a=col(G,'ect_a_like')>0;v=col(G,'ect_v_like')>0;print('    a-like',round(float(a[m].mean()),3),'v-like',round(float(v[m].mean()),3),'| real a',round(float((col(Rb,"ect_a_like")>0)[nm&clean&rok].mean()),3),'v',round(float((col(Rb,"ect_v_like")>0)[nm&clean&rok].mean()),3))
# amplitudes: drawn target spread vs real clean, generated spread, and generated-vs-target error
print('\nAMPLITUDE IQR ratio vs clean real, per band (target drawn | generated) and target->output error sd / real-iqr')
for q in AK:
 rv=col(Rb,'f1_'+q);rows=[]
 for k in range(1):
  tq=np.array([t[q] for t in TG[k]]);G={r['id']:r for r in read_csv(out/f's0_k{k}.csv')};gq=col(G,'f1_'+q)
  for b in B:
   s=I['band']==b;ri=iqr(rv[s&clean]);e=gq[s]-tq[s];e=e[np.isfinite(e)]
   rows.append(f'{iqr(tq[s])/ri:.2f}|{iqr(gq[s])/ri:.2f} err {np.std(e)/ri:.2f} bias {np.median(e)/ri:+.2f} corr {np.corrcoef(tq[s][np.isfinite(gq[s])],gq[s][np.isfinite(gq[s])])[0,1]:.2f}')
 print(f'{q:8s}','  '.join(rows))
print('\nT V1 positive (>0.05 mV) by band: target',[round(float(np.mean(np.array([t["t_v1_mv"] for t in TG[0]])[I["band"]==b]>.05)),2) for b in B],
 'generated',[round(float(np.nanmean(col({r["id"]:r for r in read_csv(out/"s0_k0.csv")},"f1_t_v1_mv")[I["band"]==b]>.05)),2) for b in B],
 'real clean',[round(float(np.nanmean(col(Rb,"f1_t_v1_mv")[(I["band"]==b)&clean]>.05)),2) for b in B],'real all',[round(float(np.nanmean(col(Rb,"f1_t_v1_mv")[I["band"]==b]>.05)),2) for b in B])
