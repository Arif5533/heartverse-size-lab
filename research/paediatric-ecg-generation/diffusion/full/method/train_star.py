"""Train the improved generator arms A* and B* (method development; trains on gen_train, monitors on gen_val).

Same network family, optimiser, batch, dropout and rare-rhythm weights as diffusion/train.py. Changes, identical
for both arms (so A* and B* still differ only in developmental knowledge):
  1. rhythm skeleton + artifact flag as 4 extra input channels (skeleton.py);
  2. robust per-lead scale (artifact-free gen_train RMS) and signals clipped to +-5 mV (the artifact rule);
  3. optional toddler weight (ages 1-2 drawn more often);
  4. optional amplitude targets for arm B (--amps): T V1, R V1, S V1, R V6, S V6, T V5 as a further target group.
Arm B* additionally gets the Stage 1 targets and simulator pretraining, as B did; arm A* gets neither.

  python3 train_star.py --arm B --steps 20000 --pretrain-steps 8000 --out runs_star/B_s0 --seed 20261028
  python3 train_star.py --arm A --steps 28000 --out runs_star/A_s0 --seed 20261028
  python3 train_star.py --arm B --steps 20 --pretrain-steps 10 --out runs_star/smoke_B     # smoke test
"""
import sys,argparse,json,time,copy,datetime,math
from pathlib import Path
import numpy as np,torch
from torch import nn
import torch.nn.functional as Fn
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common
from common import D
import train as T0                      # diffusion/train.py: load_real, load_sim, constants (unchanged)
from model import UNet,cond_vector,alpha_sigma,TARGETS
import skeleton as SK
CLIP_MV=SK.ART_MV
AMPS=['t_v1_mv','r_v1_mv','s_v1_mv','r_v6_mv','s_v6_mv','t_v5_mv']   # optional amplitude targets (arm B with --amps)
AMP_DIM=2*len(AMPS)+1
def amp_stats(feat_rows,train_mask):
 st={}
 for k in AMPS:
  v=np.array([common.num(f.get(k)) if f.get('ok')=='1' else np.nan for f in feat_rows])[train_mask];lo,hi=np.nanpercentile(v,[1,99]);v=np.clip(v,lo,hi);st[k]=(float(np.nanmean(v)),float(np.nanstd(v)))
 return st
def encode_amps(rows,stats):
 """rows: dicts with the AMPS keys (mV) -> standardised values clipped to +-4 and a mask; missing -> masked."""
 v=np.zeros((len(rows),len(AMPS)),'float32');m=np.zeros_like(v)
 for i,r in enumerate(rows):
  for j,k in enumerate(AMPS):
   x=common.num(r.get(k))
   if np.isfinite(x):v[i,j]=np.clip((x-stats[k][0])/stats[k][1],-4,4);m[i,j]=1
 return v,m
def cond_full(age,male,lab,tv,tm,av=None,am=None,drop=None):
 """model.cond_vector, plus the amplitude-target group [values*mask, mask, presence] when av is given."""
 c=cond_vector(age,male,lab,tv,tm,drop)
 if av is None:return c
 keep=(am.sum(1,keepdim=True)>0).float()
 if drop is not None and 'amps' in drop:keep=keep*(~drop['amps']).float()[:,None]
 return torch.cat([c,av*am*keep,am*keep,keep],1)
class SkelUNet(UNet):
 """The shared U-Net with 4 extra input channels (rhythm skeleton + artifact flag); 8 output leads as before."""
 def __init__(s,extra=4,cond_extra=0,emb=256,**arch):
  super().__init__(**arch);ch=arch.get('ch',64);stem=arch.get('stem',1);s.extra=extra
  if cond_extra:from model import COND_DIM;s.c=nn.Sequential(nn.Linear(COND_DIM+cond_extra,emb),nn.SiLU(),nn.Linear(emb,emb))
  s.inp=nn.Conv1d(8+extra,ch,7,padding=3) if stem==1 else nn.Conv1d(8+extra,ch,2*stem,stride=stem,padding=stem//2)
 def forward(s,x,t,cond,skel):return super().forward(torch.cat([x,skel],1),t,cond)
def render_batch(S,idx,dev):
 return torch.from_numpy(np.stack([SK.render(S['pos'][i],S['typ'][i],float(S['flag'][i])) for i in idx])).to(dev)
def batch(X,scale,meta,S,idx,dev):
 x=torch.from_numpy(np.clip(X[idx].astype('float32'),-CLIP_MV,CLIP_MV)/scale).to(dev);g=lambda k:torch.from_numpy(meta[k][idx]).to(dev)
 a=(g('amps'),g('amask')) if 'amps' in meta else (None,None)
 return x,g('age'),g('male'),g('labels'),g('targets'),g('tmask'),render_batch(S,idx,dev),a[0],a[1]
def loss_fn(model,x0,cond,skel):
 t=torch.rand(x0.shape[0],device=x0.device)*(1-2e-3)+1e-3;a,s=alpha_sigma(t);a=a[:,None,None];s=s[:,None,None]
 eps=torch.randn_like(x0);return Fn.mse_loss(model(a*x0+s*eps,t,cond,skel),a*eps-s*x0)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--arm',required=True,choices=['A','B']);ap.add_argument('--steps',type=int,default=20000);ap.add_argument('--pretrain-steps',type=int,default=0)
 ap.add_argument('--out',required=True);ap.add_argument('--seed',type=int,default=20261028);ap.add_argument('--toddler-weight',type=float,default=1.);ap.add_argument('--ch',type=int,default=64);ap.add_argument('--resume',action='store_true');ap.add_argument('--amps',action='store_true')
 a=ap.parse_args();out=HERE/a.out;out.mkdir(parents=True,exist_ok=True);dev='cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu')
 X,_,meta,stats=T0.load_real(use_targets=a.arm=='B');S=SK.real();scale=S['scale'].astype('float32')[None,:,None]
 tr=np.where(meta['split']=='gen_train')[0];va=np.where(meta['split']=='gen_val')[0];L=T0.LABELS;astats=None
 assert not (a.amps and a.arm!='B'),'amplitude targets are for arm B only'
 if a.amps:
  rows=common.read_csv(D/'data/real.csv');fb={r['record_id']:r for r in common.read_csv(D/'data/real_features.csv')};fr=[fb.get(r['record_id'],{}) for r in rows]
  astats=amp_stats(fr,meta['split']=='gen_train');meta['amps'],meta['amask']=encode_amps([f if f.get('ok')=='1' else {} for f in fr],astats)
 w=1+(T0.RARE_WEIGHT-1)*((meta['labels'][tr][:,L.index('pac')]+meta['labels'][tr][:,L.index('pvc')])>0);w=w*np.where(meta['age'][tr]<3,a.toddler_weight,1.);w=w/w.sum()
 pre=a.pretrain_steps
 if pre:
  XS,MS=T0.load_sim(stats);z=np.load(HERE/'skeleton_sim.npz');SS={k:z[k] for k in z.files}
  if a.arm=='A':MS['targets'][:]=0;MS['tmask'][:]=0
  if a.amps:
   srows=common.read_csv(D/'data/sim.csv');sb={r['record_id']:r for r in common.read_csv(D/'data/sim_features.csv')};MS['amps'],MS['amask']=encode_amps([sb.get(r['record_id'],{}) if sb.get(r['record_id'],{}).get('ok')=='1' else {} for r in srows],astats)
 arch=dict(T0.ARCH,ch=a.ch);torch.manual_seed(a.seed);rng=np.random.default_rng(a.seed);model=SkelUNet(cond_extra=AMP_DIM if a.amps else 0,**arch).to(dev);ema=copy.deepcopy(model).eval()
 opt=torch.optim.AdamW(model.parameters(),lr=T0.LR,weight_decay=1e-4);step=0;log=[];B=T0.BATCH
 if a.resume and (out/'last.pt').exists():
  ck=torch.load(out/'last.pt',map_location=dev,weights_only=False);model.load_state_dict(ck['model']);ema.load_state_dict(ck['ema']);opt.load_state_dict(ck['opt']);step=ck['step'];log=ck['log'];rng=np.random.default_rng(a.seed+step)
 cfg={'arm':a.arm,'star':True,'arch':arch,'steps':a.steps,'pretrain_steps_sim':pre,'batch':B,'lr':T0.LR,'ema':T0.EMA,'p_drop':T0.P_DROP,'rare_weight':T0.RARE_WEIGHT,'toddler_weight':a.toddler_weight,
  'labels':L,'targets':TARGETS if a.arm=='B' else None,'target_stats':stats,'lead_scale':S['scale'].tolist(),'clip_mv':CLIP_MV,'skeleton_channels':4,'seed':a.seed,'amp_targets':AMPS if a.amps else None,'amp_stats':astats,
  'params':sum(p.numel() for p in model.parameters()),'device':dev,'n_train':len(tr),'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 (out/'config.json').write_text(json.dumps(cfg,indent=1));print(json.dumps({k:cfg[k] for k in ['arm','params','n_train','device']}),flush=True)
 vi=va[np.random.default_rng(0).choice(len(va),256,replace=False)]
 def val_loss(m):
  tot=0
  for s in range(0,256,64):
   x,age,male,lab,tv,tm,sk,av,am=batch(X,scale,meta,S,vi[s:s+64],dev);torch.manual_seed(1000+s)
   with torch.no_grad():tot+=float(loss_fn(m,x,cond_full(age,male,lab,tv,tm,av,am),sk))
  return tot/4
 t0=time.time();model.train();every=200 if pre+a.steps>=400 else 5
 while step<pre+a.steps:
  if step<pre:x,age,male,lab,tv,tm,sk,av,am=batch(XS,scale,MS,SS,rng.choice(len(XS),B),dev)
  else:x,age,male,lab,tv,tm,sk,av,am=batch(X,scale,meta,S,tr[rng.choice(len(tr),B,p=w)],dev)
  drop={k:torch.rand(B,device=dev)<T0.P_DROP for k in ['age','sex','labels','targets','amps']}
  loss=loss_fn(model,x,cond_full(age,male,lab,tv,tm,av,am,drop),sk);opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step();step+=1
  with torch.no_grad():
   for pe,pm in zip(ema.parameters(),model.parameters()):pe.mul_(T0.EMA).add_(pm.detach(),alpha=1-T0.EMA)
  if step%every==0:
   log.append({'step':step,'phase':'sim' if step<=pre else 'real','train_loss':float(loss),'sec_per_step':(time.time()-t0)/every});t0=time.time()
   if step%1000==0:log[-1]['val_loss_ema']=val_loss(ema)
   print(json.dumps(log[-1]),flush=True)
  if step%2000==0 or step==pre+a.steps:
   torch.save({'model':model.state_dict(),'ema':ema.state_dict(),'opt':opt.state_dict(),'step':step,'log':log},out/'last.pt');torch.save({'ema':ema.state_dict(),'step':step,'config':cfg},out/'ema.pt')
 (out/'log.json').write_text(json.dumps(log,indent=1))
if __name__=='__main__':main()
