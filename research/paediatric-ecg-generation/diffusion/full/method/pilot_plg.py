"""Method pilot (development data only): prior-likelihood guidance (PLG) vs per-sample conditioning.

Subset of gen_val: up to 64 requests per age band (seed 20261201). One generated sample per request (noise seed
20261128, 50 DDIM steps, classifier-free guidance 1.5). Configurations:
  A28            age/sex/labels only, no developmental knowledge
  B              per-sample Stage 1 targets (current method)
  A28+PLG lam    developmental prior as guidance toward a region (lam = 0.25, 0.5, 1.0)
  A28+point      same guidance machinery, pulled toward ONE prior draw per sample (ablation: point vs region)
Scored against ALL real gen_val ECGs of the same age band: Fréchet distance and PRDC in the ptbxl_cnn embedding
(independent of features.py), plus age fit: mean prior NLL of the features.py-measured features and the
original age-centile bias. Exploratory method development; never touches the hold-out or external sets.

  /usr/bin/python3 pilot_plg.py   -> method/pilot_plg.json
"""
import sys,json,time
from pathlib import Path
import numpy as np,torch
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common,metrics_full as M,fd_full as F
from common import D,OUT,SETS,read_csv,roundtrip,LABELS
from model import UNet,cond_vector,encode_targets,sample,limb_from_8
from measure_full import measure_array
from guide import sample_plg,prior_nll
from prior import request_priors
import proxy as PX
from scipy.signal import resample_poly
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def load_model(run,dev):
 ck=torch.load(D/run/'ema.pt',map_location=dev,weights_only=False);cfg=ck['config'];m=UNet(**cfg.get('arch',{})).to(dev).eval();m.load_state_dict(ck['ema']);return m,cfg
def to12(x8,scale):return resample_poly(limb_from_8(x8*scale),125,64,axis=-1)[...,:5000].astype('float16').astype('float32')
if __name__=='__main__':
 dev='mps' if torch.backends.mps.is_available() else 'cpu'
 req_all=read_csv(SETS/'gen_val/requests.csv');I_all=M.request_info(req_all);rng=np.random.default_rng(20261201)
 sub=np.concatenate([rng.permutation(np.where(I_all['band']==b)[0])[:64] for _,_,b in common.BANDS]);req=[req_all[i] for i in sub];n=len(req)
 scale=np.array(json.loads((D/'data/protocol.json').read_text())['lead_rms_mv_gen_train'],'float32')[None,:,None]
 T=lambda a:torch.as_tensor(np.asarray(a,'float32'),device=dev)
 age,male,lab=T([float(r['age']) for r in req]),T([float(r['male']) for r in req]),T(common.label_matrix(req))
 mu,L=request_priors(req);mu,L=T(mu),T(L);proxy=PX.load(dev)
 pts,_=encode_targets([__import__('targets').draw(float(r['age']),float(r['male']),np.array([float(r[l]) for l in LABELS]),np.random.default_rng(7000+i)) for i,r in enumerate(req)],PX.stats());pts=T(pts)
 drop={k:torch.ones(n,dtype=torch.bool,device=dev) for k in ['age','sex','labels','targets']}
 A,_=load_model('runs/A28_s20261028',dev);Bm,bcfg=load_model('runs/B',dev)
 from targets_full import profile_targets;tv,tm=encode_targets(profile_targets(req,0),bcfg['target_stats'])
 configs={'A28':('A',0,'density'),'B':('B',0,'density'),'A28+PLG 0.25':('A',.25,'density'),'A28+PLG 0.5':('A',.5,'density'),'A28+PLG 1.0':('A',1.,'density'),'A28+point 0.5':('A',.5,'point')}
 outs={}
 for name,(base,lam,mode) in configs.items():
  f=HERE/f"pilot_{name.replace(' ','_').replace('+','p')}.npy"
  if f.exists():outs[name]=np.load(f).astype('float32');log('cached',name);continue
  res=[]
  for s in range(0,n,64):
   b=slice(s,min(n,s+64));nb=b.stop-b.start;g=torch.Generator(device='cpu').manual_seed(20261128+s)
   if base=='B':c=cond_vector(age[b],male[b],lab[b],T(tv[b]),T(tm[b]));u=cond_vector(age[b],male[b],lab[b],T(tv[b]),T(tm[b]),{k:v[:nb] for k,v in drop.items()});net=Bm
   else:c=cond_vector(age[b],male[b],lab[b]);u=cond_vector(age[b],male[b],lab[b],drop={k:v[:nb] for k,v in drop.items()});net=A
   x=sample_plg(net,c,u,(nb,8,2560),proxy,mu[b],L[b],lam=lam,mode=mode,point=pts[b],generator=g)
   res.append(x.cpu().numpy())
  x12=to12(np.concatenate(res),scale);np.save(f,x12.astype('float16'));outs[name]=x12;log('generated',name)
 # references: all real gen_val ECGs (round trip), embeddings with the sensitivity encoder
 pca=F.PCA(np.load(OUT/'gen_train/real/emb_ptbxl_cnn.npy'));Er=pca(F.embed_ptbxl(roundtrip(np.load(SETS/'gen_val/real8.npy'))))
 st=PX.stats();res={}
 Rtab=M.table(read_csv(OUT/'gen_val/real/real.csv'),req_all)
 for name,x in outs.items():
  Eg=pca(F.embed_ptbxl(x));row={}
  for _,_,bnd in common.BANDS:
   ig=np.array([i for i,r in enumerate(req) if r['band']==bnd]);ir=np.where(I_all['band']==bnd)[0]
   row[f'fd_{bnd}']=F.frechet(Eg[ig],Er[ir])
   d=np.sqrt(((Eg[ig][:,None]-Er[ir][None])**2).sum(-1));rr=np.sort(np.sqrt(((Er[ir][:,None]-Er[ir][None])**2).sum(-1)),1)[:,5];rg=np.sort(np.sqrt(((Eg[ig][:,None]-Eg[ig][None])**2).sum(-1)),1)[:,5]
   row[f'precision_{bnd}']=float((d<rr[None]).any(1).mean());row[f'recall_{bnd}']=float((d.T<rg[None]).any(1).mean())
  row['fd_mean']=float(np.mean([row[f'fd_{b}'] for _,_,b in common.BANDS]));row['recall_mean']=float(np.mean([row[f'recall_{b}'] for _,_,b in common.BANDS]));row['precision_mean']=float(np.mean([row[f'precision_{b}'] for _,_,b in common.BANDS]))
  meas=measure_array(x,[r['request_id'] for r in req]);G=M.table(meas,req)
  from model import TARGETS
  ft=[{k:(G['f1_'+('qrs_axis_wrapped_deg' if k=='qrs_axis_deg' else k)][i] if ('f1_'+('qrs_axis_wrapped_deg' if k=='qrs_axis_deg' else k)) in G else float('nan')) for k in TARGETS} for i in range(n)]
  v,m=encode_targets(ft,st);ok=m.all(1)
  nll=prior_nll(torch.tensor(v[ok]),mu.cpu()[ok],L.cpu()[ok],'density').numpy();row['prior_nll_measured']=float(np.mean(nll));row['measured_ok']=float(ok.mean())
  I=M.request_info(req);row['age_centile_bias']=M.age_centile_bias(G,None,I,np.arange(n));row['false_early_beats']=M.false_early(G,None,I,np.arange(n))
  res[name]=row;log(name,{k:round(v,3) for k,v in row.items() if k in ('fd_mean','recall_mean','precision_mean','prior_nll_measured','age_centile_bias','false_early_beats')})
 (HERE/'pilot_plg.json').write_text(json.dumps(res,indent=1))
 print(f"\n{'config':16s} {'FD':>7s} {'recall':>7s} {'prec':>6s} {'NLL':>7s} {'bias':>6s} {'early':>6s}  FD by band 1-2/3-5/6-9/10-14")
 for k,r in res.items():print(f"{k:16s} {r['fd_mean']:7.2f} {r['recall_mean']:7.3f} {r['precision_mean']:6.3f} {r['prior_nll_measured']:7.2f} {r['age_centile_bias']:6.3f} {r['false_early_beats']:6.3f}  "+'/'.join(f"{r[f'fd_{b}']:.1f}" for _,_,b in common.BANDS))
