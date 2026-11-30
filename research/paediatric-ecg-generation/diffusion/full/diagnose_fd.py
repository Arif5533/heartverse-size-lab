"""Exploratory diagnosis (development data only): why does B score worse than A28 on the embedding Fréchet distance?
Per age band: FD split into mean-shift and covariance parts, spread (trace of covariance) vs real, PRDC recall,
plus feature-level spread and amplitude checks. Not part of the registered analysis.
  /usr/bin/python3 diagnose_fd.py
"""
import glob,json
import numpy as np
from scipy import linalg
import common,fd_full as F,metrics_full as M
from common import D,OUT,SETS,read_csv,roundtrip
RUNS={'B':['runs/B','runs/B_s1','runs/B_s2'],'A28':['runs/A28_s20261028','runs/A28_s1','runs/A28_s2']}
def parts(a,b):
 mu=((a.mean(0)-b.mean(0))**2).sum();s1,s2=np.cov(a,rowvar=False),np.cov(b,rowvar=False);cov=np.trace(s1)+np.trace(s2)-2*np.trace(np.real(linalg.sqrtm(s1@s2)))
 return float(mu),float(cov),float(np.trace(s1)),float(np.trace(s2))
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'))
 xr=roundtrip(np.load(SETS/'gen_val/real8.npy'));Er=pca(F.embed_ptbxl(xr));R=M.table(read_csv(OUT/'gen_val/real/real.csv'),req,cent=False)
 res={}
 for arm,runs in RUNS.items():
  for j,run in enumerate(runs):
   x=np.load(sorted(glob.glob(str(D/run/'eval/generated_n1004_s50_g1.5_step*.npy')))[0]).astype('float32');Eg=pca(F.embed_ptbxl(x))
   G=M.table(read_csv(OUT/f'gen_val_old_cache/{arm}/s{j}_k0.csv'),req,cent=False);pr=F.prdc_indicators(Eg,Er,I)
   for _,_,b in common.BANDS:
    ib=np.where(I['band']==b)[0];mu,cov,tg,tr=parts(Eg[ib],Er[ib])
    d=res.setdefault(arm,{}).setdefault(b,[]);d.append({'fd':mu+cov,'mean_shift':mu,'cov_part':cov,'spread_gen':tg,'spread_real':tr,'recall':float(np.nanmean(pr['recall'][ib])),'precision':float(np.nanmean(pr['precision'][ib])),
     'big_amp':float(np.mean(np.abs(x[ib]).max((1,2))>10)),
     **{f'sd_ratio_{k}':float(np.nanstd(G['f1_'+k][ib])/np.nanstd(R['f1_'+k][ib])) for k in ('heart_rate_bpm','qrs_ms','qt_ms','pr_ms','qrs_axis_wrapped_deg','r_v5_mv','s_v1_mv','t_v5_mv','rmssd_ms')},
     **{f'mean_diff_sd_{k}':float((np.nanmean(G['f1_'+k][ib])-np.nanmean(R['f1_'+k][ib]))/np.nanstd(R['f1_'+k][ib])) for k in ('heart_rate_bpm','qrs_ms','qt_ms','pr_ms','qrs_axis_wrapped_deg','r_v5_mv','s_v1_mv','t_v5_mv','rmssd_ms')}})
 avg={a:{b:{k:float(np.mean([r[k] for r in rs])) for k in rs[0]} for b,rs in bs.items()} for a,bs in res.items()}
 (OUT/'gen_val/diagnose_fd.json').write_text(json.dumps(avg,indent=1))
 keys=['fd','mean_shift','cov_part','spread_gen','spread_real','recall','precision','big_amp']
 for b in [x[2] for x in common.BANDS]:
  print(f'\n== age {b} (n={int((I["band"]==b).sum())})');print(f'{"":22s}{"B":>9s}{"A28":>9s}')
  for k in keys+[k for k in avg['B'][b] if k.startswith('sd_ratio') or k.startswith('mean_diff')]:print(f'{k:22s}{avg["B"][b][k]:9.3f}{avg["A28"][b][k]:9.3f}')
