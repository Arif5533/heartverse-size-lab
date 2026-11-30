"""DiffuSETS and SE-Diff adapted to the ZZU pediatric data (pilot, Gate 3). Nov 18, 2026.

Their own code is reused unchanged wherever possible: VAE architecture + loss (DiffuSETS vae/vae_model.py),
conditional U-Nets, training loops (DiffuSETS utils/train.train_model, SE-Diff utils/simulator_trainer.train_model),
the SE-Diff simulator loss and mini decoder, and the DiffuSETS DDPM sampler (utils/inference.generation_from_net).

Adaptations (all forced by our data or by privacy; reported in the README):
  * Data: the same ZZU gen_train records as our A/B (8,532), 12 leads derived from 8 (Einthoven/Goldberger),
    resampled to 1,024 samples (102.4 Hz) as in both papers, in mV, no normalisation (as in their dataset code).
  * Text conditioning: both papers embed clinical text with an external web API (DiffuSETS: a university server;
    SE-Diff: OpenAI). We do not send patient text off-site. Our 7 rhythm labels are a deterministic function of the
    text, so the 7-dim multi-hot label vector replaces the text embedding (text_embed_dim=7).
  * Age, sex and heart rate are used exactly as in their condition dict. Training uses each record's measured
    heart rate (missing -> training median for its age band). Generation uses the heart rate drawn from the Stage 1
    profiles for each request, identical to the targets our model B receives (targets.draw_all, seed 20261029).
  * One VAE, trained once on ZZU, is shared by both (both papers use this same VAE architecture). DiffuSETS' recipe:
    AdamW 1e-4, OneCycle (max 2e-4), batch 256, cyclic KL weight 0.1..1.0; we run 300 epochs (~10k steps) because
    ZZU is ~100x smaller than MIMIC-IV-ECG. Latents are sampled with the encoder noise, as in their encoding script.
  * SE-Diff prerequisites are not published. We rebuild them the way the paper describes: the simulator prior is an
    ECGSYN (ODE) first-cycle template per rhythm the ODE can represent (sinus rhythm, sinus bradycardia, sinus
    tachycardia), at the training median heart rate of that rhythm (age-agnostic, as in SE-Diff), each lead scaled to
    the median amplitude of real first cycles of that rhythm. PAC/PVC have no ODE template and get no simulator loss
    (their code skips labels without a prior). The mini decoder (latent -> first cycle, 61 samples) is trained by MSE
    on real first cycles extracted with their extract_first_cycle.
  * Data loader shuffles each epoch (theirs does not).
  * Checkpoint: their 'best' checkpoint is used if their loop saved one (it only saves below a fixed loss of 50, tuned
    for MIMIC latents); otherwise the final model after all 200 epochs.
  * Batch: DiffuSETS 2048 (as published); SE-Diff 2048 (published 4096 does not fit a 24 GB GPU). 200 epochs each.

Steps (prep on the Mac, the rest on a GPU):
  python zzu_baselines.py prep            -> zzu/data_102.npz, zzu/requests.json
  python zzu_baselines.py vae             -> zzu/vae.pth ; latents -> zzu/latents.pt
  python zzu_baselines.py sediff_prereq   -> zzu/mini_decoder.pth, zzu/simulator_prior.pkl
  python zzu_baselines.py train diffusets|sediff --seed S   -> zzu/<model>_s<S>/unet_best.pth (+ their logs)
  python zzu_baselines.py generate diffusets|sediff --seed S -> zzu/<model>_s<S>/generated_external.npy
"""
import os,sys,json,csv,math,pickle,logging,argparse,importlib
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__));DIFF=os.path.join(HERE,'..','diffusion');OUT=os.environ.get('ZZU_OUT',os.path.join(HERE,'zzu'))
LABELS=['normal','sinus_tachycardia','sinus_bradycardia','sinus_arrhythmia','pac','pvc','other_findings']
TEXT={'normal':'sinus rhythm|normal ecg','sinus_tachycardia':'sinus tachycardia','sinus_bradycardia':'sinus bradycardia',
 'sinus_arrhythmia':'sinus arrhythmia','pac':'premature atrial contractions','pvc':'premature ventricular contractions','other_findings':'other findings'}
PRIORITY=['pvc','pac','sinus_tachycardia','sinus_bradycardia','normal','sinus_arrhythmia','other_findings']
L=1024;FS=102.4
DEV=os.environ.get('DEV','cuda');SMOKE=os.environ.get('SMOKE')=='1'   # SMOKE=1 DEV=cpu: tiny run to test the pipeline
def text_of(lab):return '|'.join(TEXT[k] for k in PRIORITY if lab[LABELS.index(k)]>0) or 'other findings'
def use_repo(name):
 """Import modules from one baseline repo (both use the module names vae/unet/utils)."""
 for m in [m for m in list(sys.modules) if m.split('.')[0] in ('vae','unet','utils','dataset')]:del sys.modules[m]
 sys.path=[p for p in sys.path if not p.endswith(('DiffuSETS','SE-Diff'))];sys.path.insert(0,os.path.join(HERE,name))

def prep():
 from scipy.signal import resample
 sys.path.insert(0,DIFF);from model import limb_from_8;from targets import draw_all
 rows=list(csv.DictReader(open(os.path.join(DIFF,'data/real.csv'))));X=np.load(os.path.join(DIFF,'data/real.npz'))['x']
 feats={r['record_id']:r for r in csv.DictReader(open(os.path.join(DIFF,'data/real_features.csv')))}
 x12=limb_from_8(X.astype('float32'));x=resample(x12,L,axis=-1).transpose(0,2,1).astype('float16')   # (N, 1024, 12) mV
 age=np.array([float(r['age']) for r in rows],'float32');male=np.array([float(r['male']) for r in rows],'float32')
 lab=np.array([[float(r[k]) for k in LABELS] for r in rows],'float32');split=np.array([r['split'] for r in rows])
 def hr(r):
  f=feats.get(r['record_id'],{})
  try:v=float(f.get('heart_rate_bpm'));return v if f.get('ok')=='1' and np.isfinite(v) else np.nan
  except (TypeError,ValueError):return np.nan
 hrs=np.array([hr(r) for r in rows],'float32');band=np.digitize(age,[3,6,10])
 for b in range(4):
  m=(band==b)&np.isnan(hrs);hrs[m]=np.nanmedian(hrs[(band==b)&(split=='gen_train')])
 os.makedirs(OUT,exist_ok=True)
 np.savez(os.path.join(OUT,'data_102.npz'),x=x,age=age,male=male,lab=lab,hr=hrs,split=split,text=np.array([text_of(l) for l in lab]))
 va=np.where(split=='gen_val')[0];t=draw_all(age[va],male[va],lab[va],seed=20261029)
 req={'record_ids':[rows[i]['record_id'] for i in va],'age':age[va].tolist(),'male':male[va].tolist(),'lab':lab[va].tolist(),
  'hr':[float(d['heart_rate_bpm']) for d in t],'text':[text_of(l) for l in lab[va]]}
 json.dump(req,open(os.path.join(OUT,'requests.json'),'w'));print('prep',x.shape,'train',int((split=='gen_train').sum()),'val',len(va),'hr missing filled',int(np.isnan(np.array([hr(r) for r in rows],'float32')).sum()))

def load():
 z=np.load(os.path.join(OUT,'data_102.npz'));d={k:z[k] for k in z.files};tr=d['split']=='gen_train';return d,tr  # amendment 2: read arrays once (npz access per item re-decompressed them)

def vae():
 import torch;use_repo('DiffuSETS');from vae.vae_model import VAE_Encoder,VAE_Decoder,loss_function
 torch.manual_seed(20261028);d,tr=load();x=torch.tensor(d['x'][tr].astype('float32'));dev=DEV
 if SMOKE:x=x[:64]
 enc,dec=VAE_Encoder().to(dev),VAE_Decoder().to(dev);params=list(enc.parameters())+list(dec.parameters())
 E,B=(2,32) if SMOKE else (300,256);steps=math.ceil(len(x)/B);opt=torch.optim.AdamW(params,lr=1e-4)
 sch=torch.optim.lr_scheduler.OneCycleLR(opt,max_lr=2e-4,epochs=E,steps_per_epoch=steps)
 for e in range(E):
  kw=(e%10+1)/10;perm=torch.randperm(len(x));tot=0
  for s in range(steps):
   X=x[perm[s*B:(s+1)*B]].to(dev);z,mu,lv=enc(X);rec=dec(z)
   loss=loss_function(rec,X,mu,lv,kw);loss['loss'].backward();opt.step();opt.zero_grad();sch.step();tot+=float(loss['mse'])
  if e%25==0 or e==E-1:print(json.dumps({'vae_epoch':e,'kl_weight':kw,'mse_per_ecg':tot/steps}),flush=True)
 torch.save({'encoder':enc.state_dict(),'decoder':dec.state_dict()},os.path.join(OUT,'vae.pth'))
 enc.eval();lat=[]
 with torch.no_grad():
  g=torch.Generator(device=dev).manual_seed(1)
  for s in range(0,64 if SMOKE else len(d['x']),512):
   X=torch.tensor(d['x'][s:s+512].astype('float32'),device=dev);lat.append(enc(X,torch.randn(len(X),4,L//8,device=dev,generator=g))[0].cpu())
  rec=dec(lat[0][:64].to(dev)).cpu();X0=torch.tensor(d['x'][:64].astype('float32'))
  print(json.dumps({'reconstruction_rmse_mV':float(((rec-X0)**2).mean().sqrt()),'signal_rms_mV':float((X0**2).mean().sqrt())}),flush=True)
 torch.save(torch.cat(lat),os.path.join(OUT,'latents.pt'));print('latents',torch.cat(lat).shape)

def sediff_prereq():
 import torch,neurokit2 as nk;from scipy.signal import resample;use_repo('SE-Diff')
 from vae.vae_model import MiniDecoderMSE;from utils.simulator_trainer import extract_first_cycle,simplify_label
 torch.manual_seed(20261028);d,tr=load();lat=torch.load(os.path.join(OUT,'latents.pt'));dev=DEV
 tr=tr[:len(lat)];lat=lat[tr]
 X=torch.tensor(d['x'][:len(tr)][tr].astype('float32')).permute(0,2,1)                     # (N, 12, 1024)
 cyc=torch.cat([extract_first_cycle(X[s:s+256],sampling_rate=FS,cycle_len=61) for s in range(0,len(X),256)])  # (N, 12, 61)
 ok=cyc.abs().sum((1,2))>0;print('first cycles found',int(ok.sum()),'of',len(cyc),flush=True)
 m=MiniDecoderMSE(target_len=61,z_channels=4,base=128).to(dev);opt=torch.optim.AdamW(m.parameters(),lr=1e-3);Z,C=lat[ok],cyc[ok]
 for e in range(2 if SMOKE else 200):
  perm=torch.randperm(len(Z));tot=0;n=0
  for s in range(0,len(Z),256):
   i=perm[s:s+256];p=m(Z[i].to(dev)).permute(0,2,1);loss=((p-C[i].to(dev))**2).mean();opt.zero_grad();loss.backward();opt.step();tot+=float(loss);n+=1
  if e%50==0 or e==199:print(json.dumps({'mini_decoder_epoch':e,'mse':tot/n}),flush=True)
 torch.save({'model_state_dict':m.state_dict()},os.path.join(OUT,'mini_decoder.pth'))
 texts=d['text'][:len(tr)][tr];simp=np.array([simplify_label(t) for t in texts]);hr=d['hr'][:len(tr)][tr];prior={}
 for lbl in ('sinus rhythm','sinus bradycardia','sinus tachycardia'):
  sel=simp==lbl
  if not sel.any():print('prior: no training records for',lbl);continue
  h=float(np.median(hr[sel]))
  sim=nk.ecg_simulate(duration=10,sampling_rate=1024,heart_rate=h,method='multileads',random_state=20261028)
  s=resample(sim[['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6']].values.T,L,axis=-1)
  tmpl=extract_first_cycle(torch.tensor(s[None],dtype=torch.float32),sampling_rate=FS,cycle_len=61)[0].numpy()
  real=C.numpy()[sel[ok.numpy()]];scale=np.median(np.ptp(real,axis=-1),axis=0)/np.maximum(np.ptp(tmpl,axis=-1),1e-6)
  prior[lbl]=(tmpl*scale[:,None]).astype('float32');print('prior',lbl,'n',int(sel.sum()),'hr',round(h,1),flush=True)
 pickle.dump(prior,open(os.path.join(OUT,'simulator_prior.pkl'),'wb'))

class ZZULatents:
 def __init__(self,d,lat,idx):self.d,self.lat,self.idx=d,lat,idx
 def __len__(self):return len(self.idx)
 def __getitem__(self,k):
  i=self.idx[k];d=self.d
  return self.lat[i],{'text_embed':[float(v) for v in d['lab'][i]],'text':str(d['text'][i]),'age':float(d['age'][i]),
   'gender':'M' if d['male'][i]>0 else 'F','hr':float(d['hr'][i])}

class FastBatches:
 """Amendment 4a: whole batches by vectorised indexing (same items and dict format as ZZULatents + default collate)."""
 def __init__(self,d,lat,idx,bs,seed):self.d,self.lat,self.idx,self.bs=d,lat,np.asarray(idx),bs;self.rng=np.random.default_rng(seed)
 def __len__(self):return int(math.ceil(len(self.idx)/self.bs))
 def __iter__(self):
  import torch;d=self.d;perm=self.rng.permutation(self.idx)
  for s in range(0,len(perm),self.bs):
   i=perm[s:s+self.bs]
   yield self.lat[i],{'text_embed':[torch.tensor(d['lab'][i,j],dtype=torch.float64) for j in range(d['lab'].shape[1])],'text':[str(t) for t in d['text'][i]],
    'age':torch.tensor(d['age'][i],dtype=torch.float64),'gender':['M' if m>0 else 'F' for m in d['male'][i]],'hr':torch.tensor(d['hr'][i],dtype=torch.float64)}

def vectorised_simulator_loss(diffused_model,decoder,xt,noise_estim,label,t,fz_val_dict,logger):
 """Amendment 4b: SE-Diff get_simulator_loss computed for all samples at once (same maths as the original loops)."""
 import torch;from utils.simulator_trainer import simplify_label
 device=xt.device;a=diffused_model.alphas_cumprod.to(device)[t].view(-1,1,1)
 x0=((xt-(1-a).sqrt()*noise_estim)/a.sqrt()).float();ecg=decoder(x0).permute(0,2,1)          # (B, 12, 61)
 fs=102.4;dt=1.0/fs;cl=61;simp=[simplify_label(l) for l in label];keep=[b for b,sl in enumerate(simp) if sl!='other' and sl in fz_val_dict]
 if not keep:z=torch.tensor(0.0,device=device);return z,z
 g=ecg[keep];fz=torch.as_tensor(np.stack([np.asarray(fz_val_dict[simp[b]],dtype='float32') for b in keep]),device=device,dtype=g.dtype)
 dg=(g[...,1:cl]-g[...,:cl-1])/dt;dfz=(fz[...,1:cl]-fz[...,:cl-1])/dt
 sim=((dg-dfz)**2).mean(-1).sum(1).sum()/len(keep)
 Dg=(g[...,1:]-g[...,:-1])/dt;Ds=(fz[...,1:]-fz[...,:-1])/dt
 I,II,III,aVR,aVL,aVF=0,1,2,3,4,5
 res=torch.stack([Dg[:,I]-(Ds[:,II]-Ds[:,III]),Dg[:,II]-(Ds[:,I]+Ds[:,III]),Dg[:,III]-(Ds[:,II]-Ds[:,I]),
  Dg[:,aVR]-(-(Ds[:,I]+Ds[:,II])*0.5),Dg[:,aVL]-((Ds[:,I]-Ds[:,III])*0.5),Dg[:,aVF]-((Ds[:,II]+Ds[:,III])*0.5)],1)
 inter=(res**2).mean((1,2)).sum()/len(keep)
 return sim,inter

def train(model,seed):
 import torch;from torch.utils.data import DataLoader;from diffusers import DDPMScheduler
 torch.manual_seed(seed);np.random.seed(seed);d,tr=load();lat=torch.load(os.path.join(OUT,'latents.pt'))
 FAIR=os.environ.get('ZZU_FAIR')=='1';out=os.path.join(OUT,f"{model}{'_fair' if FAIR else ''}_s{seed}");os.makedirs(out,exist_ok=True)
 log=logging.getLogger(model);log.setLevel('INFO');log.addHandler(logging.FileHandler(os.path.join(out,'train.log')));log.addHandler(logging.StreamHandler())
 idx=np.where(tr[:len(lat)])[0]
 if FAIR:dl=FastBatches(d,lat,idx,16 if SMOKE else 256,seed)   # amendment 4: batch 256, ~20k updates
 else:dl=DataLoader(ZZULatents(d,lat,idx),batch_size=16 if SMOKE else 2048,shuffle=True)  # we shuffle; their loaders do not
 meta={'condition':True,'device':'cuda:0'}
 E=1 if SMOKE else (590 if FAIR else 200)
 if model=='diffusets':
  use_repo('DiffuSETS');from unet.unet_conditional import ECGconditional;from utils.train import train_model
  h_={'epochs':E,'lr':1e-3,'batch_size':2048,'num_train_steps':1000,'unet_kernel_size':7,'unet_num_level':7,'beta_start':0.00085,'beta_end':0.0120}
  unet=ECGconditional(1000,kernel_size=7,num_levels=7,n_channels=4,text_embed_dim=7)
  train_model(meta=meta,save_weights_path=out,dataloader=dl,diffused_model=DDPMScheduler(num_train_timesteps=1000,beta_start=h_['beta_start'],beta_end=h_['beta_end']),unet=unet,h_=h_,logger=log)
 else:
  use_repo('SE-Diff');from unet.conditional_unet import ECGconditional;from utils.simulator_trainer import train_model;from vae.vae_model import MiniDecoderMSE
  import utils.simulator_trainer as ST
  if FAIR:ST.get_simulator_loss=vectorised_simulator_loss   # amendment 4b (identical maths, checked by check_vectorised)
  h_={'epochs':E,'lr':1e-4,'batch_size':2048,'num_train_steps':1000,'unet_kernel_size':7,'unet_num_level':7}
  unet=ECGconditional(1000,kernel_size=7,num_levels=7,n_channels=4,text_embed_dim=7)
  dec=MiniDecoderMSE(target_len=61,z_channels=4,base=128);dec.load_state_dict(torch.load(os.path.join(OUT,'mini_decoder.pth'))['model_state_dict']);dec.to('cuda' if torch.cuda.is_available() else 'cpu')
  train_model(meta=meta,save_weights_path=out,dataloader=dl,diffused_model=DDPMScheduler(num_train_timesteps=1000,beta_schedule='squaredcos_cap_v2'),
   unet=unet,decoder=dec,simulator_prior_path=os.path.join(OUT,'simulator_prior.pkl'),h_=h_,logger=log)
 torch.save(unet.state_dict(),os.path.join(out,'unet_final.pth'))  # their loops save 'best' only below a fixed loss of 50 (tuned for MIMIC)
 json.dump({'model':model,'seed':seed,'hyper':h_,'n_train':int(tr.sum()),'best_saved_by_their_loop':os.path.exists(os.path.join(out,'unet_best.pth' if model=='diffusets' else 'best_model.pth'))},open(os.path.join(out,'config.json'),'w'))

def generate(model,seed):
 import torch;from scipy.signal import resample;from diffusers import DDPMScheduler
 use_repo('DiffuSETS');from utils.inference import generation_from_net;from vae.vae_model import VAE_Decoder
 if model=='diffusets':from unet.unet_conditional import ECGconditional
 else:
  use_repo('SE-Diff');from unet.conditional_unet import ECGconditional
 dev=DEV;FAIR=os.environ.get('ZZU_FAIR')=='1';out=os.path.join(OUT,f"{model}{'_fair' if FAIR else ''}_s{seed}");req=json.load(open(os.path.join(OUT,'requests.json')))
 best=os.path.join(out,'unet_best.pth' if model=='diffusets' else 'best_model.pth');ck=best if os.path.exists(best) else os.path.join(out,'unet_final.pth')
 unet=ECGconditional(1000,kernel_size=7,num_levels=7,n_channels=4,text_embed_dim=7);unet.load_state_dict(torch.load(ck,map_location=dev));unet.to(dev).eval();print('checkpoint',os.path.basename(ck))
 sch=DDPMScheduler(num_train_timesteps=1000,beta_start=0.00085,beta_end=0.0120) if model=='diffusets' else DDPMScheduler(num_train_timesteps=1000,beta_schedule='squaredcos_cap_v2')
 sch.set_timesteps(10 if SMOKE else 1000);dec=VAE_Decoder();dec.load_state_dict(torch.load(os.path.join(OUT,'vae.pth'))['decoder']);dec.to(dev).eval()
 torch.manual_seed(20261028);n=8 if SMOKE else len(req['age']);res=[]
 for s in range(0,n,512):
  b=min(512,n-s);v=lambda k:torch.tensor(req[k][s:s+b],dtype=torch.float32,device=dev).view(b,1,1)
  te=torch.tensor(req['lab'][s:s+b],dtype=torch.float32,device=dev).unsqueeze(1)
  cond={'gender':v('male'),'age':v('age'),'heart rate':v('hr')}
  z=generation_from_net(sch,unet,b,dev,te,cond,num_channels=4,dim=L//8)
  with torch.no_grad():x=dec(z).permute(0,2,1).cpu().numpy()          # (b, 12, 1024) mV
  res.append(resample(x,5000,axis=-1).astype('float32'))               # 102.4 Hz -> 500 Hz for the shared evaluation
 X=np.concatenate(res);assert X.shape==(n,12,5000) and np.isfinite(X).all()
 if SMOKE:print('smoke generate ok',X.shape);return
 np.save(os.path.join(out,'generated_external.npy'),X)
 json.dump({'name':os.path.basename(out),'record_ids':req['record_ids'],'checkpoint':os.path.basename(ck),'notes':'see zzu_baselines.py docstring'},open(os.path.join(out,'external.json'),'w'))
 print(model,seed,X.shape,'median ptp lead II',float(np.median(np.ptp(X[:,1],axis=-1))))

def check_vectorised():
 """Numerical check: vectorised SE-Diff simulator loss == original per-sample loops."""
 import torch,pickle;use_repo('SE-Diff');from utils.simulator_trainer import get_simulator_loss;from vae.vae_model import MiniDecoderMSE;from diffusers import DDPMScheduler
 torch.manual_seed(0);sch=DDPMScheduler(num_train_timesteps=1000,beta_schedule='squaredcos_cap_v2');dec=MiniDecoderMSE(target_len=61,z_channels=4,base=128).eval()
 prior={k:np.random.default_rng(i).normal(size=(12,61)).astype('float32') for i,k in enumerate(['sinus rhythm','sinus bradycardia','sinus tachycardia'])}
 B=24;xt=torch.randn(B,4,128);ne=torch.randn(B,4,128);t=torch.randint(1,999,(B,))
 labels=(['sinus rhythm|normal ecg','sinus tachycardia','premature ventricular contractions','sinus bradycardia','other findings','sinus arrhythmia']*4)[:B]
 with torch.no_grad():
  a=get_simulator_loss(sch,dec,xt,ne,labels,t,prior,None);b=vectorised_simulator_loss(sch,dec,xt,ne,labels,t,prior,None)
 print('original',[float(v) for v in a],'vectorised',[float(v) for v in b])
 assert all(abs(float(x)-float(y))<=1e-4*max(1.0,abs(float(x))) for x,y in zip(a,b)),'MISMATCH';print('vectorised simulator loss matches original')

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('step');ap.add_argument('model',nargs='?');ap.add_argument('--seed',type=int,default=20261028);a=ap.parse_args()
 {'prep':prep,'vae':vae,'sediff_prereq':sediff_prereq,'check_vectorised':check_vectorised}.get(a.step,lambda:None)()
 if a.step=='train':train(a.model,a.seed)
 if a.step=='generate':generate(a.model,a.seed)
