"""Exploratory (development data): does stronger classifier-free guidance make the amplitude model follow its
targets more tightly, and at what cost? 300 gen_val requests (all 66 toddlers + 78 per older band), sample 0.
  /usr/bin/python3 test_guidance_amp.py"""
import sys,numpy as np
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M,fd_full as F,popprior as PP
from common import OUT,SETS,read_csv,num,roundtrip
from sample_star import generate,plan
from measure_full import measure_array
if __name__=='__main__':
 allreq=read_csv(SETS/'gen_val/requests.csv');rng=np.random.default_rng(11);sel=[]
 for _,_,b in common.BANDS:
  ix=[i for i,r in enumerate(allreq) if r['band']==b];sel+=list(rng.permutation(ix)[:78])
 sel=sorted(sel);req=[allreq[i] for i in sel];band=np.array([r['band'] for r in req]);ids=[r['request_id'] for r in req]
 sk,tg,_=plan(req,0,'population',True);K=PP.AMPK;iqr=lambda v:np.subtract(*np.nanpercentile(v,[75,25]))
 pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));Er=pca(F.embed_ptbxl(roundtrip(np.load(SETS/'gen_val/real8.npy'))))[sel];I=M.request_info(req)
 d={k:np.array([t[k] for t in tg]) for k in K+['heart_rate_bpm','qrs_ms','qt_ms']}
 print('targets: T V1 positive at 10-14 y',round(float(np.mean(d['t_v1_mv'][band=='10-14']>.05)),2))
 for g in (1.0,1.25):
  x,_,_=generate('pod3/runs_star/Bamp_s0',req,k=0,source='population',beat_guidance=1.0,guidance=g);rows=measure_array(x,ids);m={k:np.array([num(r.get('f1_'+k)) for r in rows]) for k in d}
  infl=np.mean([iqr(m[k])/iqr(d[k]) for k in K]);err=np.mean([np.nanmedian(np.abs(m[k]-d[k]))/iqr(d[k]) for k in K]);Eg=pca(F.embed_ptbxl(x))
  fd=np.mean([F.frechet(Eg[band==b],Er[band==b]) for _,_,b in common.BANDS]);dd=np.sqrt(((Eg[:,None]-Er[None])**2).sum(-1));rg=np.sort(np.sqrt(((Eg[:,None]-Eg[None])**2).sum(-1)),1)[:,5];rec=float((dd.T<rg[None]).any(1).mean())
  print(f"guidance {g}: amplitude spread measured/target {infl:.2f} | median amplitude error {err:.3f} of target IQR | interval error HR {np.nanmedian(np.abs(m['heart_rate_bpm']-d['heart_rate_bpm'])):.1f} bpm, QRS {np.nanmedian(np.abs(m['qrs_ms']-d['qrs_ms'])):.1f} ms, QT {np.nanmedian(np.abs(m['qt_ms']-d['qt_ms'])):.1f} ms | T V1 positive at 10-14: {np.nanmean(m['t_v1_mv'][band=='10-14']>.05):.2f} | distance (300 requests) {fd:.2f} | recall {rec:.2f} | peak>5 mV {np.mean(np.abs(x).max((1,2))>5):.3f}",flush=True)
