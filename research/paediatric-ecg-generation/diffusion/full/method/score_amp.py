"""Exploratory (development data): amplitude-target B* vs the previous B*, same prior and beat guidance.
  Bstar_pop2  previous best (B*, population prior, no beat guidance)
  Bstar_pop3  B*, updated prior (amplitude dims, capped coupling) + beat guidance 1.0   [isolates the model change]
  Bamp_pop    B* trained with amplitude targets, same prior and guidance
  /usr/bin/python3 score_amp.py -> pod3/amp_results.json
"""
import sys,json,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M,fd_full as F
from common import OUT,SETS,read_csv,roundtrip,num
from wave_full import crossfit_wave,wave_auroc
ARMS=['Bamp_pop_mac','Bamp_pop4'];B=[b for _,_,b in common.BANDS]
def prdc(Eg,Er,k=5):
 d=np.sqrt(((Eg[:,None]-Er[None])**2).sum(-1));rr=np.sort(np.sqrt(((Er[:,None]-Er[None])**2).sum(-1)),1)[:,k];rg=np.sort(np.sqrt(((Eg[:,None]-Eg[None])**2).sum(-1)),1)[:,k]
 return float((d<rr[None]).any(1).mean()),float((d.T<rg[None]).any(1).mean())
if __name__=='__main__':
 req=read_csv(SETS/'gen_val/requests.csv');I=M.request_info(req);n=len(req);ids=[r['request_id'] for r in req];full=np.arange(n);out=OUT/'gen_val_pod1'
 x8=np.load(SETS/'gen_val/real8.npy').astype('float32');clean=np.abs(x8).max((1,2))<=5;xr=roundtrip(x8);pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));Er=pca(F.embed_ptbxl(xr))
 Rrows=read_csv(OUT/'gen_val/real/real.csv');R=M.table(Rrows,req);Rb={r['id']:r for r in Rrows};col=lambda T,k:np.array([num(T[i].get('f1_'+k)) for i in ids]);iqr=lambda v:np.subtract(*np.nanpercentile(v,[75,25]))
 AK=['t_v1_mv','r_v1_mv','s_v1_mv','r_v6_mv','s_v6_mv','t_v5_mv','rs_ratio_v1'];res={'real':{'t_v1_positive_by_band':[float(np.nanmean(col(Rb,'t_v1_mv')[I['band']==b]>.05)) for b in B]}}
 for a in ARMS:
  f=out/a/'s0_k0.npy'
  if not f.exists():print('missing',a);continue
  x=np.load(f).astype('float32');rows=read_csv(f.with_suffix('.csv'));G=M.table(rows,req);Gb={r['id']:r for r in rows};Eg=pca(F.embed_ptbxl(x));G['wave_real'],G['wave_gen']=crossfit_wave(xr,x,I)
  fd=[F.frechet(Eg[I['band']==b],Er[I['band']==b]) for b in B];p,r_=prdc(Eg,Er);e=lambda k:np.array([num(Gb[i].get('ect_'+k)) for i in ids]);t=col(Gb,'t_v1_mv')
  fdc=[F.frechet(Eg[(I['band']==b)&clean],Er[(I['band']==b)&clean]) for b in B];res[a]={'fd_by_band_clean_real':fdc,'fd_mean_clean':float(np.mean(fdc)),'fd_by_band':fd,'fd_mean':float(np.mean(fd)),'recall':r_,'precision':p,'wave_auroc':wave_auroc(G,R,I,full),'false_early_beats_normal':M.false_early(G,R,I,full),
   'pvc_ok':float(np.nanmean(e('v_like')[I['pvc']]>0)),'pac_ok':float(np.nanmean(e('a_like')[I['pac']&~I['pvc']]>0)),'age_centile_bias':M.age_centile_bias(G,R,I,full),
   't_v1_positive_by_band':[float(np.nanmean(t[I['band']==b]>.05)) for b in B],
   'amp_spread_vs_clean_real':{k:[float(iqr(col(Gb,k)[I['band']==b])/iqr(col(Rb,k)[(I['band']==b)&clean])) for b in B] for k in AK},
   'amp_median_shift_in_real_iqr':{k:[float((np.nanmedian(col(Gb,k)[I['band']==b])-np.nanmedian(col(Rb,k)[I['band']==b]))/iqr(col(Rb,k)[I['band']==b])) for b in B] for k in AK}}
  q=res[a];print(f"{a:11s} FD {q['fd_mean']:.2f} ("+'/'.join(f'{v:.1f}' for v in fd)+f") recall {r_:.2f} wave {q['wave_auroc']:.3f} early {q['false_early_beats_normal']:.2f} PVC {q['pvc_ok']:.2f} PAC {q['pac_ok']:.2f} bias {q['age_centile_bias']:.3f} | T V1 positive "+'/'.join(f'{v:.2f}' for v in q['t_v1_positive_by_band'])
   +f" | vs CLEAN real: FD {q['fd_mean_clean']:.2f} ("+'/'.join(f'{v:.1f}' for v in fdc)+")"+f" | mean amp spread {np.mean([v for k in AK for v in q['amp_spread_vs_clean_real'][k]]):.2f} | mean |amp shift| {np.mean([abs(v) for k in AK for v in q['amp_median_shift_in_real_iqr'][k]]):.2f}",flush=True)
 print('clean real T V1 positive by band','/'.join(f'{np.nanmean(col(Rb,"t_v1_mv")[(I["band"]==b)&clean]>.05):.2f}' for b in B));print('real T V1 positive by band','/'.join(f'{v:.2f}' for v in res['real']['t_v1_positive_by_band']),'| real floor FD by band 8.1/3.1/2.0/1.0')
 (HERE/'pod3').mkdir(exist_ok=True);(HERE/'pod3/amp_results.json').write_text(json.dumps(res,indent=1))
