"""Differentiable feature proxy for prior-likelihood guidance (method development, development data only).

A small 1D CNN maps an ECG in the diffusion model's space (8 independent leads, 256 Hz, 10 s, divided by the per-lead
gen_train RMS) to B's 11 encoded targets (heart rate, PR, P, QRS, QT as normalised logs; QRS/T/P axes as sin, cos),
i.e. model.encode_targets of the features.py measurements. Missing measurements are masked in the loss.
Trained on real gen_train ECGs only; validated on gen_val. Never sees the hold-out or external sets.

  /usr/bin/python3 proxy.py train     -> method/proxy.pt, method/proxy_val.json
"""
import sys,json,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import common
from common import D,read_csv,num
from model import encode_targets,TARGETS
import torch,torch.nn as nn
OUT=HERE
def net():
 layers=[];c=8
 for w,k in ((32,15),(64,9),(96,7),(128,7),(128,5),(128,5)):layers+=[nn.Conv1d(c,w,k,stride=2,padding=k//2),nn.GroupNorm(8,w),nn.GELU()];c=w
 return nn.Sequential(*layers,nn.AdaptiveAvgPool1d(1),nn.Flatten(),nn.Linear(c,128),nn.GELU(),nn.Linear(128,11))
def stats():return torch.load(D/'runs/B/ema.pt',map_location='cpu',weights_only=False)['config']['target_stats']
def data():
 rows=read_csv(D/'data/real.csv');feats={r['record_id']:r for r in read_csv(D/'data/real_features.csv')}
 X=np.load(D/'data/real.npz')['x'];scale=np.array(json.loads((D/'data/protocol.json').read_text())['lead_rms_mv_gen_train'],'float32')[:,None]
 t=[{k:(num(feats[r['record_id']].get(k)) if feats.get(r['record_id'],{}).get('ok')=='1' else float('nan')) for k in TARGETS} for r in rows]
 v,m=encode_targets(t,stats());split=np.array([r['split'] for r in rows])
 return X,scale,v.astype('float32'),m.astype('float32'),split
def load(dev='cpu'):
 f=net();f.load_state_dict(torch.load(OUT/'proxy.pt',map_location=dev));return f.to(dev).eval()
if __name__=='__main__' and sys.argv[1:]==['train']:
 dev='mps' if torch.backends.mps.is_available() else 'cpu';torch.manual_seed(0);rng=np.random.default_rng(0)
 X,scale,v,m,split=data();tr,va=np.where(split=='gen_train')[0],np.where(split=='gen_val')[0]
 f=net().to(dev);opt=torch.optim.AdamW(f.parameters(),lr=1e-3,weight_decay=1e-4);E=25;sched=torch.optim.lr_scheduler.OneCycleLR(opt,1e-3,total_steps=E*int(np.ceil(len(tr)/64)))
 T=lambda a:torch.from_numpy(np.asarray(a)).to(dev)
 def batch(idx,aug):
  x=X[idx].astype('float32')/scale
  if aug:x=x*rng.uniform(.9,1.1,(len(idx),1,1)).astype('float32')+rng.normal(0,.02,x.shape).astype('float32')   # mild robustness to generated-signal quirks
  return T(x),T(v[idx]),T(m[idx])
 def evaluate():
  f.eval();err=[];msk=[]
  with torch.no_grad():
   for s in range(0,len(va),256):x,y,mm=batch(va[s:s+256],False);err.append(((f(x)-y)**2*mm).cpu().numpy());msk.append(mm.cpu().numpy())
  f.train();e,mm=np.concatenate(err),np.concatenate(msk);return (e.sum(0)/mm.sum(0)).tolist()
 t0=time.time()
 for ep in range(E):
  for s in range(0,len(tr),64):
   x,y,mm=batch(rng.permutation(tr)[:64] if False else tr[rng.permutation(len(tr))[:64]],True)
   loss=(((f(x)-y)**2)*mm).sum()/mm.sum().clamp(min=1);opt.zero_grad();loss.backward();opt.step();sched.step()
  if ep%5==4 or ep==E-1:print(f'epoch {ep+1} val mse per target',[round(e,3) for e in evaluate()],f'{time.time()-t0:.0f}s',flush=True)
 torch.save(f.state_dict(),OUT/'proxy.pt')
 names=['hr','pr','p','qrs','qt','qrs_sin','qrs_cos','t_sin','t_cos','p_sin','p_cos'];val=evaluate()
 (OUT/'proxy_val.json').write_text(json.dumps({'val_mse_per_target (targets are standardised; 1.0 = no skill)':dict(zip(names,val))},indent=1));print('saved proxy',dict(zip(names,[round(x,3) for x in val])))
