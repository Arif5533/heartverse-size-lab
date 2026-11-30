"""Train a generator arm.

  python3 train.py --arm A --steps 40000 --out runs/A
  python3 train.py --arm A --steps 300 --out runs/smoke      # smoke test
  python3 train.py --arm A --out runs/A --resume             # continue from the last checkpoint
  python3 train.py --arm B --steps 20000 --pretrain-steps 8000 --out runs/B

Arm A: real gen_train ECGs, conditioned on age, sex and labels; targets never given.
Arm B: identical, plus (1) Stage 1 measurements as target conditioning (normalised with the real gen_train
statistics) and (2) --pretrain-steps steps on simulator ECGs (data/sim.*) before the same --steps on real data.
B's extra simulator steps are additional compute; its real-data steps equal A's.
Both arms: identical network, optimiser, batch size, steps on real data, label dropout and sampling weights
(PAC/PVC records drawn 3x as often, so rare rhythms are seen enough). gen_val is used only for a monitoring loss.
"""
from pathlib import Path
import argparse,csv,json,time,copy,datetime
import numpy as np,torch
from model import UNet,cond_vector,loss_fn,encode_targets,TARGETS
ROOT=Path(__file__).resolve().parent;DATA=ROOT/'data'
LABELS=['normal','sinus_tachycardia','sinus_bradycardia','sinus_arrhythmia','pac','pvc','other_findings']
P_DROP=.15;BATCH=32;LR=2e-4;EMA=.999;RARE_WEIGHT=3.
ARCH=dict(ch=64,mult=(1,2,4,4),stem=2)  # stem 2: internal resolution 128 Hz; 0.8 s/step on an M4
def load_real(use_targets):
 X=np.load(DATA/'real.npz')['x'];rows=list(csv.DictReader((DATA/'real.csv').open()));prot=json.loads((DATA/'protocol.json').read_text())
 scale=np.array(prot['lead_rms_mv_gen_train'],'float32')[None,:,None]
 meta={'age':np.array([float(r['age']) for r in rows],'float32'),'male':np.array([float(r['male']) for r in rows],'float32'),
  'labels':np.array([[float(r[l]) for l in LABELS] for r in rows],'float32'),'split':np.array([r['split'] for r in rows])}
 feats={r['record_id']:r for r in csv.DictReader((DATA/'real_features.csv').open())}
 tr=meta['split']=='gen_train';fr=[feats.get(r['record_id'],{}) for r in rows]
 vals={k:np.array([float(f.get(k) or 'nan') for f in fr]) for k in TARGETS}
 stats={k:(float(np.nanmean(np.log(vals[k][tr]))),float(np.nanstd(np.log(vals[k][tr])))) for k in TARGETS if k not in ('qrs_axis_deg','t_axis_deg','p_axis_deg')}
 tv,tm=encode_targets([{k:vals[k][i] for k in TARGETS} for i in range(len(rows))],stats)
 if not use_targets:tm[:]=0
 meta['targets'],meta['tmask']=tv,tm
 return X,scale,meta,stats
def load_sim(stats):
 X=np.load(DATA/'sim.npz')['x'];rows=list(csv.DictReader((DATA/'sim.csv').open()));fr={r['record_id']:r for r in csv.DictReader((DATA/'sim_features.csv').open())}
 meta={'age':np.array([float(r['age']) for r in rows],'float32'),'male':np.array([float(r['male']) for r in rows],'float32'),'labels':np.array([[float(r[l]) for l in LABELS] for r in rows],'float32')}
 meta['targets'],meta['tmask']=encode_targets([{k:float(fr[r['record_id']].get(k) or 'nan') for k in TARGETS} for r in rows],stats)
 return X,meta
def batch(X,scale,meta,idx,dev):
 x=torch.from_numpy(X[idx].astype('float32')/scale).to(dev)
 g=lambda k:torch.from_numpy(meta[k][idx]).to(dev)
 return x,g('age'),g('male'),g('labels'),g('targets'),g('tmask')
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--arm',default='A');ap.add_argument('--steps',type=int,default=40000);ap.add_argument('--out',default='runs/A');ap.add_argument('--resume',action='store_true');ap.add_argument('--seed',type=int,default=20261028);ap.add_argument('--pretrain-steps',type=int,default=0)
 a=ap.parse_args();out=ROOT/a.out;out.mkdir(parents=True,exist_ok=True);dev='cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu')
 assert a.arm in ('A','B');pre=a.pretrain_steps  # Nov 17 2026: arm A may also pretrain on simulator ECGs (simulator-only ablation); its targets stay hidden
 X,scale,meta,stats=load_real(use_targets=a.arm!='A');tr=np.where(meta['split']=='gen_train')[0];va=np.where(meta['split']=='gen_val')[0]
 w=1+(RARE_WEIGHT-1)*((meta['labels'][tr][:,LABELS.index('pac')]+meta['labels'][tr][:,LABELS.index('pvc')])>0);w=w/w.sum()
 if pre:
  XS,MS=load_sim(stats);print('simulator pretraining set',len(XS),flush=True)
  if a.arm=='A':MS['targets'][:]=0;MS['tmask'][:]=0
 torch.manual_seed(a.seed);rng=np.random.default_rng(a.seed);model=UNet(**ARCH).to(dev);ema=copy.deepcopy(model).eval()
 opt=torch.optim.AdamW(model.parameters(),lr=LR,weight_decay=1e-4);step=0;log=[]
 if a.resume and (out/'last.pt').exists():
  ck=torch.load(out/'last.pt',map_location=dev,weights_only=False);model.load_state_dict(ck['model']);ema.load_state_dict(ck['ema']);opt.load_state_dict(ck['opt']);step=ck['step'];log=ck['log'];rng=np.random.default_rng(a.seed+step)
 cfg={'arm':a.arm,'arch':ARCH,'steps':a.steps,'pretrain_steps_sim':pre,'batch':BATCH,'lr':LR,'ema':EMA,'p_drop':P_DROP,'rare_weight':RARE_WEIGHT,'labels':LABELS,'targets':TARGETS if a.arm!='A' else None,'target_stats':stats,
  'params':sum(p.numel() for p in model.parameters()),'device':dev,'n_train':len(tr),'n_val':len(va),'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 (out/'config.json').write_text(json.dumps(cfg,indent=1));print(json.dumps({k:cfg[k] for k in ['arm','params','n_train','n_val','device']}),flush=True)
 vb=batch(X,scale,meta,va[np.random.default_rng(0).choice(len(va),256,replace=False)],dev)
 def val_loss(m):
  g=torch.Generator(device='cpu').manual_seed(1);tot=0
  for s in range(0,256,64):
   x,age,male,lab,tv,tm=[v[s:s+64] for v in vb];torch.manual_seed(1000+s)
   with torch.no_grad():tot+=float(loss_fn(m,x,cond_vector(age,male,lab,tv,tm)))
  return tot/4
 t0=time.time();model.train()
 while step<pre+a.steps:
  if step<pre:x,age,male,lab,tv,tm=batch(XS,scale,MS,rng.choice(len(XS),BATCH),dev)  # simulator phase (arm B)
  else:idx=tr[rng.choice(len(tr),BATCH,p=w)];x,age,male,lab,tv,tm=batch(X,scale,meta,idx,dev)
  drop={k:torch.rand(BATCH,device=dev)<P_DROP for k in ['age','sex','labels','targets']}
  loss=loss_fn(model,x,cond_vector(age,male,lab,tv,tm,drop));opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step();step+=1
  with torch.no_grad():
   for pe,pm in zip(ema.parameters(),model.parameters()):pe.mul_(EMA).add_(pm.detach(),alpha=1-EMA)
  if step%200==0:
   log.append({'step':step,'phase':'sim' if step<=pre else 'real','train_loss':float(loss),'sec_per_step':(time.time()-t0)/200});t0=time.time()
   if step%1000==0:log[-1]['val_loss_ema']=val_loss(ema)
   print(json.dumps(log[-1]),flush=True)
  if pre and step==pre:torch.save({'ema':ema.state_dict(),'step':step,'config':cfg},out/'pretrained_sim.pt')
  if step%2000==0 or step==pre+a.steps:
   torch.save({'model':model.state_dict(),'ema':ema.state_dict(),'opt':opt.state_dict(),'step':step,'log':log},out/'last.pt')
   torch.save({'ema':ema.state_dict(),'step':step,'config':cfg},out/'ema.pt')
 (out/'log.json').write_text(json.dumps(log,indent=1))
if __name__=='__main__':main()
