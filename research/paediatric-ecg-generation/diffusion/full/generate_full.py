"""Generate ECGs for our arms on a request set (protocol arms B, B_donor, Bfix, A28, VCG_simulator).

  /usr/bin/python3 generate_full.py --set gen_val --arm B --run runs/B --j 0 [--samples 0,1,2] [--n 16]

  B        profile targets (targets.py draw, seed TARGET_SEEDS[k]); noise start; guidance 1.5, 50 steps
  B_donor  the same B checkpoint; targets from a real gen_train donor (targets_full.donor_targets, DONOR_SEEDS[k])
  Bfix     protocol_fixes C2: start from the VCG simulator ECG for the request noised to t = 0.8; targets = the
           simulator's imposed timing; guidance 1.5, 50 steps
  A28      no targets; noise start; guidance 1.5, 50 steps
  VCG      the Stage 2 simulator alone (no network); its 8 independent leads take the same path as B's output
Noise seed SAMPLE_SEEDS[k]; simulator seed SAMPLE_SEEDS[k] * 100000 + request index. Output:
out/<set>/<arm>/s<j>_k<k>.npy (n, 12, 5000) float16 mV at 500 Hz, aligned with sets/<set>/requests.csv, plus .json.
Hold-out and external sets refuse to run before the protocol is locked and registered.
"""
import argparse,json,sys
import numpy as np
import common
from common import D,EXP,OUT,SETS,LABELS,SAMPLE_SEEDS,read_csv,require_lock,roundtrip
sys.path.insert(0,str(EXP/'vcg-simulator'))
RHY=['pvc','pac','sinus_tachycardia','sinus_bradycardia']
def rhythm(r):
 for k in RHY:
  if r[k]=='1':return k
 return 'sinus'
def sim_item(item):
 i,r,k=item;from simulate import simulate
 x,m=simulate(age=float(r['age']),male=int(float(r['male'])),rhythm=rhythm(r),seed=SAMPLE_SEEDS[k]*100000+i)
 return x.astype('float32'),m['target']
def simulate_all(req,k):
 from multiprocessing import Pool;from scipy.signal import resample_poly
 with Pool(8) as p:S=p.map(sim_item,[(i,r,k) for i,r in enumerate(req)],chunksize=8)
 x8=np.stack([s[0][[0,1,6,7,8,9,10,11]] for s in S]);return resample_poly(x8,64,125,axis=-1)[...,:2560].astype('float32'),[s[1] for s in S]
def network(run,req,k,mode,targets):
 import torch
 from model import UNet,cond_vector,sample,encode_targets
 dev='cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu')
 ck=torch.load(D/run/'ema.pt',map_location=dev,weights_only=False);cfg=ck['config'];net=UNet(**cfg.get('arch',{})).to(dev).eval();net.load_state_dict(ck['ema'])
 scale=np.array(json.loads((D/'data/protocol.json').read_text())['lead_rms_mv_gen_train'],'float32')[None,:,None]
 age=np.array([float(r['age']) for r in req],'float32');male=np.array([float(r['male']) for r in req],'float32');lab=common.label_matrix(req);n=len(req)
 tv,tm=(encode_targets(targets,cfg['target_stats']) if targets is not None else (None,None))
 if cfg['arm']=='A':assert targets is None,'arm A checkpoints take no targets'
 out=[];g=torch.Generator(device='cpu').manual_seed(SAMPLE_SEEDS[k])
 for s in range(0,n,64):
  b=slice(s,min(n,s+64));nb=b.stop-b.start;T=lambda v:torch.as_tensor(np.asarray(v[b],'float32'),device=dev)
  tvb=None if tv is None else T(tv);tmb=None if tm is None else T(tm)
  cond=cond_vector(T(age),T(male),T(lab),tvb,tmb);drop={q:torch.ones(nb,dtype=torch.bool,device=dev) for q in ['age','sex','labels','targets']}
  unc=cond_vector(T(age),T(male),T(lab),tvb,tmb,drop)
  if mode=='siminit':x=sample(net,cond,unc,(nb,8,2560),steps=50,guidance=1.5,x_init=T(SIM8/scale),t_start=.8)
  else:x=sample(net,cond,unc,(nb,8,2560),steps=50,guidance=1.5,x_init=torch.randn((nb,8,2560),generator=g).to(dev),t_start=1.)
  out.append(x.cpu().numpy()*scale)
 return roundtrip(np.concatenate(out)),{'checkpoint_step':int(ck['step']),'arm_in_checkpoint':cfg['arm'],'device':dev}
SIM8=None
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--set',required=True);ap.add_argument('--arm',required=True,choices=['B','B_donor','Bfix','A28','VCG'])
 ap.add_argument('--run',default='');ap.add_argument('--j',type=int,default=0);ap.add_argument('--samples',default='0,1,2');ap.add_argument('--n',type=int,default=0);a=ap.parse_args()
 require_lock(a.set);req=read_csv(SETS/a.set/'requests.csv');req=req[:a.n] if a.n else req
 out=OUT/(f'{a.set}_smoke{a.n}' if a.n else a.set)/a.arm;out.mkdir(parents=True,exist_ok=True)
 for k in [int(v) for v in a.samples.split(',')]:
  f=out/f's{a.j}_k{k}.npy'
  if f.exists():print('exists',f);continue
  meta={'set':a.set,'arm':a.arm,'run':a.run,'j':a.j,'k':k,'noise_seed':SAMPLE_SEEDS[k],'n':len(req)}
  if a.arm=='VCG':
   x8,_=simulate_all(req,k);x=roundtrip(x8);meta['simulator_seed']=f'{SAMPLE_SEEDS[k]}*100000+i'
  elif a.arm=='Bfix':
   SIM8,tg=simulate_all(req,k);x,info=network(a.run,req,k,'siminit',tg);meta.update(info,t_start=.8,targets='simulator imposed')
  else:
   if a.arm=='B':from targets_full import profile_targets;tg=profile_targets(req,k);meta['targets']='Stage 1 profiles'
   elif a.arm=='B_donor':from targets_full import donor_targets;tg,inf=donor_targets(req,k);meta.update(targets='real gen_train donors',exact_match=inf['exact_match'],fallback=inf['fallback_band_sex'])
   else:tg=None;meta['targets']='none'
   x,info=network(a.run,req,k,'default',tg);meta.update(info)
  np.save(f,x.astype('float16'));f.with_suffix('.json').write_text(json.dumps(meta,indent=1));print('saved',f,x.shape,flush=True)
