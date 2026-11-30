"""Baselines for the full study (diffusion/protocol_full_baselines.json): DiffuSETS x4 and SSSD-ECG x2.
New code; the pilot's zzu_baselines.py (hash-pinned) is imported for its VAE, data file and batching, unchanged.

DiffuSETS (github.com/PKUDigitalHealth/DiffuSETS @ c21c74b; their U-Net, training loop and DDPM sampler):
  scratch   ZZU VAE; label vector (7) as text embedding; 2,400 epochs at batch 256 (~81.6k updates, the paper's
            update count); their lr 1e-3, cosine schedule; checkpoints at 50/75/100% (epochs 1200/1800/2400).
  targets   as scratch, text embedding = [labels (7), B's 11 encoded targets * mask, mask (11)] = 29 dims; at
            generation the targets are drawn from the Stage 1 profiles exactly as for B.
  finetune  published adult model (DiffuSETS_KT prerequisites: unet_model.pth, vae_model.pth; MIMIC-IV-ECG) with
            its adult VAE frozen; text embedding = the authors' E-72B embedding of the fixed label phrase (cached
            once, phrases built only from the 7 label names); 600 epochs at batch 256 (~20.4k updates), lr 1e-4;
            checkpoints at epochs 300/450/600.
  adult_asis the published adult model and VAE unchanged; same phrases; children's age/sex/heart rate.
  Age, sex and heart rate go in their condition dict; generation heart rate = the Stage 1 profile draw.
SSSD-ECG (github.com/AI4HealthUOL/SSSD-ECG, MIT; their SSSD_ECG network, schedule T=200, loss and sampler, here
  re-written device-agnostically with identical maths): 8 channels I, V1-V6, aVF at 100 Hz, 1000 samples, mV.
  finetune  published PTB-XL model; label vector = 71 PTB-XL slots (our labels mapped: normal -> NORM + SR,
            sinus_tachycardia -> STACH, sinus_bradycardia -> SBRAD, sinus_arrhythmia -> SARRH, pac -> PAC,
            pvc -> PVC) + 3 new rows (other_findings, age/14, male), new rows initialised to zero;
            30,000 steps, Adam 2e-4, batch 6 (their loader); checkpoints at 15k/22.5k/30k.
  adult_asis published PTB-XL model unchanged, 71-dim label vector only (no age/sex input exists).
All outputs: (n, 12, 5000) mV at 500 Hz (their native rate resampled), saved to
diffusion/full/out/<set>/<arm>/s<j>_k<k>.npy, rows aligned with diffusion/full/sets/<set>/requests.csv.

  python full_baselines.py embed_phrases                       # once: 37 phrases -> zzu/text_embed_kt.json
  python full_baselines.py train  diffusets_scratch|diffusets_targets|diffusets_finetune|sssd_finetune --seed S
  python full_baselines.py generate <arm> --set gen_val --seed S --j J [--ckpt 100] [--sampler ddpm|ddim100] [--samples 0,1,2]
Env: DEV=cuda|mps|cpu, SMOKE=1 (tiny run), PREREQ=<folder with the published weights>.
"""
import os,sys,json,math,argparse,logging
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE)
import zzu_baselines as ZB
FULL=os.path.join(HERE,'..','diffusion','full');sys.path.insert(0,FULL)
import common as C
DEV=os.environ.get('DEV','cuda');SMOKE=os.environ.get('SMOKE')=='1';PREREQ=os.environ.get('PREREQ',os.path.join(HERE,'prerequisites'))
OUT=ZB.OUT;L=ZB.L
EPOCHS={'diffusets_scratch':2400,'diffusets_targets':2400,'diffusets_finetune':600,'diffusets_finetune_lab':600}
CKPT_EPOCH={a:{50:e//2,75:e*3//4,100:e} for a,e in EPOCHS.items()}
SSSD_STEPS=30000;SSSD_CKPT={50:15000,75:22500,100:30000}
PTBXL_SLOTS={'normal':[46,61],'sinus_tachycardia':[62],'sinus_bradycardia':[59],'sinus_arrhythmia':[58],'pac':[49],'pvc':[54]}   # sorted PTB-XL SCP codes (71)
STD12=[0,1,8,9,10,11,2,3,4,5,6,7]   # their 12-lead order [I, II, V1-V6, III, aVR, aVL, aVF] -> standard I, II, III, aVR, aVL, aVF, V1-V6
def log_to(path):
 lg=logging.getLogger(path);lg.setLevel('INFO');lg.addHandler(logging.FileHandler(path));lg.addHandler(logging.StreamHandler());return lg
# ---------------- shared inputs ----------------
def b_target_stats():
 import torch;return torch.load(os.path.join(C.D,'runs/B/ema.pt'),map_location='cpu',weights_only=False)['config']['target_stats']
def encoded_targets(rows):
 from model import encode_targets;v,m=encode_targets(rows,b_target_stats());return np.c_[v*m,m].astype('float32')   # 22 dims
def train_targets():
 """Each gen_train record's own measured targets (as B was trained), aligned with zzu/data_102.npz rows."""
 from model import TARGETS;feats={r['record_id']:r for r in C.read_csv(os.path.join(C.D,'data/real_features.csv'))}
 rows=C.read_csv(os.path.join(C.D,'data/real.csv'));return encoded_targets([{k:C.num(feats.get(r['record_id'],{}).get(k)) if feats.get(r['record_id'],{}).get('ok')=='1' else float('nan') for k in TARGETS} for r in rows])
def phrase_embeddings():
 p=os.path.join(OUT,'text_embed_kt.json')
 if not os.path.exists(p):
  if SMOKE:rng=np.random.default_rng(0);return {t:rng.normal(size=8192).astype('float32') for t in set(ZB.text_of(l) for l in np.eye(7))|{ZB.text_of(l) for l in ZB.load()[0]['lab']}}
  raise SystemExit('run embed_phrases first')
 return {k:np.asarray(v,'float32') for k,v in json.load(open(p)).items()}
def embed_phrases():
 """The only data sent off-site: the fixed label phrases (no patient data), once, to the authors' embedding service."""
 ZB.use_repo('DiffuSETS');from utils.text_to_emb import get_text_embedding
 d,_=ZB.load();phrases=sorted(set(str(t) for t in d['text']));assert len(phrases)<=64
 allowed={part for v in ZB.TEXT.values() for part in v.split('|')}   # the fixed label words only
 for ph in phrases:assert set(ph.split('|'))<=allowed,('not a fixed label phrase',ph)
 emb={}
 for ph in phrases:
  v=get_text_embedding(ph);assert v is not None and len(v)==8192,(ph,None if v is None else len(v));emb[ph]=v
 json.dump(emb,open(os.path.join(OUT,'text_embed_kt.json'),'w'));print('embedded',len(emb),'phrases, dim 8192')
def requests(set_name,k,need_targets=False):
 """Generation requests of a set: age, sex, labels, phrase, profile heart rate and targets (sample k)."""
 C.require_lock(set_name);req=C.read_csv(os.path.join(C.SETS,set_name,'requests.csv'))
 if SMOKE:req=req[:8]
 lab=C.label_matrix(req);out={'req':req,'age':np.array([float(r['age']) for r in req],'float32'),'male':np.array([float(r['male']) for r in req],'float32'),'lab':lab,'text':[ZB.text_of(l) for l in lab]}
 if os.environ.get('HR_SOURCE')=='population':   # same generator and seed as sample_star.plan(source='population'): identical heart rates to B*_pop
  sys.path.insert(0,os.path.join(FULL,'method'));import popprior as PP;rng=np.random.default_rng(C.TARGET_SEEDS[k]+31);out['hr']=np.array([PP.draw_request(r,rng,'gauss')[0]['heart_rate_bpm'] for r in req],'float32')
 else:
  from targets_full import profile_targets;tg=profile_targets(req,k);out['hr']=np.array([t['heart_rate_bpm'] for t in tg],'float32')
  if need_targets:out['targets']=encoded_targets(tg)
 return out
def save(set_name,arm,j,k,x,meta):
 out=os.path.join(FULL,'out',f'{set_name}_smoke' if SMOKE else set_name,arm);os.makedirs(out,exist_ok=True)
 assert x.shape[1:]==(12,5000) and np.isfinite(x).all();f=os.path.join(out,f's{j}_k{k}.npy');np.save(f,x.astype('float16'))
 json.dump(meta,open(f[:-4]+'.json','w'),indent=1);print('saved',f,x.shape,'median lead II p2p',float(np.median(np.ptp(x[:,1],-1))),flush=True)
# ---------------- DiffuSETS ----------------
class Batches:
 """Batches in the format their train_epoch_channels expects; text_embed as a (dim, B) array (their code transposes)."""
 def __init__(self,lat,te,age,male,hr,idx,bs,seed):self.lat,self.te,self.age,self.male,self.hr,self.idx,self.bs=lat,te,age,male,hr,np.asarray(idx),bs;self.rng=np.random.default_rng(seed)
 def __len__(self):return int(math.ceil(len(self.idx)/self.bs))
 def __iter__(self):
  import torch;perm=self.rng.permutation(self.idx)
  for s in range(0,len(perm),self.bs):
   i=perm[s:s+self.bs]
   yield self.lat[i],{'text_embed':self.te[i].T,'age':torch.tensor(self.age[i],dtype=torch.float64),'gender':['M' if m>0 else 'F' for m in self.male[i]],'hr':torch.tensor(self.hr[i],dtype=torch.float64)}
def adult_vae():
 ZB.use_repo('DiffuSETS');from vae.vae_model import VAE_Encoder,VAE_Decoder;import torch
 ck=torch.load(os.path.join(PREREQ,'vae_model.pth'),map_location='cpu') if not SMOKE else None
 enc,dec=VAE_Encoder(),VAE_Decoder()
 if ck is not None:
  print('adult VAE file keys:',list(ck.keys())[:6],flush=True);dec.load_state_dict(ck['decoder'])
  if 'encoder' in ck:enc.load_state_dict(ck['encoder'])
  else:raise SystemExit('NO_ENCODER: adult vae_model.pth has no encoder weights; fine-tuning needs them')
 return enc,dec
def unet(arm):
 ZB.use_repo('DiffuSETS');from unet.unet_conditional import ECGconditional;import torch
 dim={'diffusets_scratch':7,'diffusets_targets':29,'diffusets_finetune':8192,'diffusets_adult_asis':8192,'diffusets_finetune_lab':8192}[arm]
 net=ECGconditional(1000,kernel_size=7,num_levels=7,n_channels=4,text_embed_dim=dim)
 if arm in ('diffusets_finetune','diffusets_adult_asis','diffusets_finetune_lab') and not SMOKE:net.load_state_dict(torch.load(os.path.join(PREREQ,'unet_model.pth'),map_location='cpu'))
 if arm=='diffusets_finetune_lab':
  class LabelLayer(torch.nn.Module):
   """Fallback when the authors' text-embedding service is unreachable: a trainable linear map from our 7 labels to the
   8192-d text-embedding input of the pretrained adult model. Everything else is the published model."""
   def __init__(s,unet):super().__init__();s.unet=unet;s.proj=torch.nn.Linear(7,8192,bias=False);torch.nn.init.normal_(s.proj.weight,std=.02)
   def forward(s,x,t,text_embed,cond=None):return s.unet(x,t,s.proj(text_embed),cond)
  net=LabelLayer(net)
 return net
def train_diffusets(arm,seed):
 import torch;from diffusers import DDPMScheduler;ZB.use_repo('DiffuSETS');from utils.train import train_model
 torch.manual_seed(seed);np.random.seed(seed);d,tr=ZB.load();idx=np.where(tr)[0];dev=DEV
 out=os.path.join(OUT,f'full_{arm}_s{seed}');os.makedirs(out,exist_ok=True);lg=log_to(os.path.join(out,'train.log'))
 if arm in ('diffusets_finetune','diffusets_finetune_lab'):
  enc,_=adult_vae();enc.to(dev).eval();g=torch.Generator(device='cpu').manual_seed(1);lat=[]
  with torch.no_grad():
   for s in range(0,len(d['x']) if not SMOKE else 64,512):
    X=torch.tensor(d['x'][s:s+512].astype('float32'));lat.append(enc(X.to(dev),torch.randn(len(X),4,L//8,generator=g).to(dev))[0].cpu())
  lat=torch.cat(lat)
  if arm=='diffusets_finetune':emb=phrase_embeddings();te=np.stack([emb[str(t)] for t in d['text'][:len(lat)]])
  else:te=d['lab'][:len(lat)].astype('float32')
 else:
  lat=torch.load(os.path.join(OUT,'latents.pt'))   # ZZU VAE latents (zzu_baselines.py vae)
  te=d['lab'].astype('float32') if arm=='diffusets_scratch' else np.c_[d['lab'],train_targets()].astype('float32')
 idx=idx[idx<len(lat)];E=1 if SMOKE else EPOCHS[arm]
 dl=Batches(lat,te,d['age'],d['male'],d['hr'],idx,16 if SMOKE else 256,seed)
 h_={'epochs':E,'lr':1e-4 if arm.startswith('diffusets_finetune') else 1e-3,'batch_size':256,'num_train_steps':1000,'unet_kernel_size':7,'unet_num_level':7,'beta_start':0.00085,'beta_end':0.0120}
 net=unet(arm);train_model(meta={'condition':True,'device':'cuda:0'},save_weights_path=out,dataloader=dl,diffused_model=DDPMScheduler(num_train_timesteps=1000,beta_start=h_['beta_start'],beta_end=h_['beta_end']),unet=net,h_=h_,logger=lg)
 torch.save(net.state_dict(),os.path.join(out,'unet_final.pth'))
 json.dump({'arm':arm,'seed':seed,'hyper':h_,'n_train':int(len(idx)),'updates':int(E*len(dl)),'checkpoint_epochs':CKPT_EPOCH[arm]},open(os.path.join(out,'config.json'),'w'),indent=1)
def generate_diffusets(arm,set_name,seed,j,ckpt,sampler,samples):
 import torch;from scipy.signal import resample;from diffusers import DDPMScheduler,DDIMScheduler
 ZB.use_repo('DiffuSETS');from utils.inference import generation_from_net;from vae.vae_model import VAE_Decoder
 dev=DEV;net=unet(arm)
 if arm!='diffusets_adult_asis':
  folder=os.path.join(OUT,f'full_{arm}_s{seed}');e=CKPT_EPOCH[arm][ckpt]
  f=os.path.join(folder,'unet_final.pth' if (ckpt==100 or SMOKE) else f'unet_{e}.pth');net.load_state_dict(torch.load(f,map_location='cpu'))
 net.to(dev).eval()
 if arm in ('diffusets_finetune','diffusets_adult_asis','diffusets_finetune_lab'):_,dec=adult_vae()
 else:dec=VAE_Decoder();dec.load_state_dict(torch.load(os.path.join(OUT,'vae.pth'),map_location='cpu')['decoder'])
 dec.to(dev).eval();emb=phrase_embeddings() if arm in ('diffusets_finetune','diffusets_adult_asis') else None
 Sch=DDPMScheduler if sampler=='ddpm' else DDIMScheduler;sch=Sch(num_train_timesteps=1000,beta_start=0.00085,beta_end=0.0120);sch.set_timesteps(10 if SMOKE else (1000 if sampler=='ddpm' else 100))
 for k in samples:
  R=requests(set_name,k,arm=='diffusets_targets');n=len(R['age']);res=[];torch.manual_seed(C.SAMPLE_SEEDS[k])
  if arm in ('diffusets_scratch','diffusets_finetune_lab'):TE=R['lab']
  elif arm=='diffusets_targets':TE=np.c_[R['lab'],R['targets']]
  else:TE=np.stack([emb[t] for t in R['text']])
  for s in range(0,n,512):
   b=min(512,n-s);v=lambda a:torch.tensor(a[s:s+b],dtype=torch.float32,device=dev).view(b,1,1)
   te=torch.tensor(TE[s:s+b],dtype=torch.float32,device=dev).unsqueeze(1)
   z=generation_from_net(sch,net,b,dev,te,{'gender':v(R['male']),'age':v(R['age']),'heart rate':v(R['hr'])},num_channels=4,dim=L//8)
   with torch.no_grad():x=dec(z).permute(0,2,1).cpu().numpy()
   res.append(resample(x,5000,axis=-1).astype('float32'))
  save(set_name,{'diffusets_scratch':'DiffuSETS_scratch','diffusets_targets':'DiffuSETS_targets','diffusets_finetune':'DiffuSETS_finetune','diffusets_adult_asis':'DiffuSETS_adult_asis','diffusets_finetune_lab':'DiffuSETS_finetune_lab'}[arm],j,k,np.concatenate(res),
   {'arm':arm,'seed':seed,'checkpoint_pct':ckpt,'sampler':sampler,'noise_seed':C.SAMPLE_SEEDS[k],'set':set_name})
# ---------------- SSSD-ECG ----------------
def sssd_net(n_classes):
 sys.path.insert(0,os.path.join(HERE,'SSSD-ECG/src/sssd'));import re
 from models.SSSD_ECG import SSSD_ECG
 cfg=json.loads(re.sub(r',(\s*[}\]])',r'\1',open(os.path.join(HERE,'SSSD-ECG/src/sssd/config/config_SSSD_ECG.json')).read()))
 wc=dict(cfg['wavenet_config']);wc['label_embed_classes']=n_classes
 if SMOKE:wc.update(num_res_layers=2,res_channels=32,skip_channels=32)
 return SSSD_ECG(**wc),cfg['diffusion_config']
def sssd_schedule(dc,dev):
 import torch;T=dc['T'];beta=torch.linspace(dc['beta_0'],dc['beta_T'],T);alpha=1-beta;ab=torch.cumprod(alpha,0)
 sigma=torch.cat([beta[:1],beta[1:]*(1-ab[:-1])/(1-ab[1:])]).sqrt()   # their calc_diffusion_hyperparams: Sigma_t = sqrt(beta_t (1 - ab_{t-1}) / (1 - ab_t))
 return {'T':T,'Alpha':alpha.to(dev),'Alpha_bar':ab.to(dev),'Sigma':sigma.to(dev)}
def sssd_label(lab,age=None,male=None,extended=True):
 v=np.zeros((len(lab),74 if extended else 71),'float32')
 for i,l in enumerate(lab):
  for name,slots in PTBXL_SLOTS.items():
   if l[C.LABELS.index(name)]>0:v[i,slots]=1
  if extended:v[i,71]=l[C.LABELS.index('other_findings')];v[i,72]=age[i]/14;v[i,73]=male[i]
 return v
def sssd_pretrained(net,extended):
 import torch
 if SMOKE:return net
 import glob;f=sorted(glob.glob(os.path.join(PREREQ,'sssd','*.pkl')));assert f,'published SSSD-ECG checkpoint not found in PREREQ/sssd'
 sd=torch.load(f[-1],map_location='cpu');sd=sd.get('model_state_dict',sd)
 if extended:
  w=sd['embedding.weight'];assert w.shape[0]==71;new=torch.zeros(74,w.shape[1]);new[:71]=w;sd['embedding.weight']=new
 net.load_state_dict(sd);return net
def sssd_data():
 from scipy.signal import resample_poly
 rows=C.read_csv(os.path.join(C.D,'data/real.csv'));X=np.load(os.path.join(C.D,'data/real.npz'))['x'];tr=np.array([r['split']=='gen_train' for r in rows])
 from model import limb_from_8;x12=limb_from_8(X[tr].astype('float32'));x100=resample_poly(x12,100,256,axis=-1)[...,:1000].astype('float32')   # 256 -> 100 Hz
 x8=x100[:,[0,6,7,8,9,10,11,5]]   # I, V1-V6, aVF (their 8 channels)
 sub=[r for r,t in zip(rows,tr) if t];lab=C.label_matrix(sub);age=np.array([float(r['age']) for r in sub],'float32');male=np.array([float(r['male']) for r in sub],'float32')
 return x8,sssd_label(lab,age,male)
def train_sssd(seed):
 import torch;torch.manual_seed(seed);np.random.seed(seed);dev=DEV
 out=os.path.join(OUT,f'full_sssd_finetune_s{seed}');os.makedirs(out,exist_ok=True);lg=log_to(os.path.join(out,'train.log'))
 x8,lab=sssd_data();net,dc=sssd_net(74);net=sssd_pretrained(net,True).to(dev);dh=sssd_schedule(dc,dev);opt=torch.optim.Adam(net.parameters(),lr=2e-4)
 steps=4 if SMOKE else SSSD_STEPS;rng=np.random.default_rng(seed);n=0;mse=torch.nn.MSELoss()
 while n<steps:
  for s in range(0,len(x8)-5,6):   # their loader: batch 6, shuffle, drop_last
   if s==0:perm=rng.permutation(len(x8))
   b=perm[s:s+6];a=torch.from_numpy(x8[b]).to(dev);y=torch.from_numpy(lab[b]).to(dev);B=len(b)
   t=torch.randint(dh['T'],size=(B,1,1),device=dev);z=torch.randn_like(a);xt=dh['Alpha_bar'][t].sqrt()*a+(1-dh['Alpha_bar'][t]).sqrt()*z
   loss=mse(net((xt,y,t.view(B,1))),z);opt.zero_grad();loss.backward();opt.step();n+=1
   if n%500==0 or SMOKE:lg.info(json.dumps({'step':n,'loss':float(loss)}))
   if n in SSSD_CKPT.values() or (SMOKE and n==steps):torch.save({'model_state_dict':net.state_dict()},os.path.join(out,f'{n}.pkl'))
   if n>=steps:break
 json.dump({'arm':'sssd_finetune','seed':seed,'steps':steps,'lr':2e-4,'batch':6,'label_dims':74,'checkpoints':SSSD_CKPT},open(os.path.join(out,'config.json'),'w'),indent=1)
def generate_sssd(arm,set_name,seed,j,ckpt,samples):
 import torch;from scipy.signal import resample_poly;dev=DEV;ext=arm=='sssd_finetune'
 net,dc=sssd_net(74 if ext else 71)
 if ext:
  f=os.path.join(OUT,f'full_sssd_finetune_s{seed}',f'{4 if SMOKE else SSSD_CKPT[ckpt]}.pkl');net.load_state_dict(torch.load(f,map_location='cpu')['model_state_dict'])
 else:net=sssd_pretrained(net,False)
 net.to(dev).eval();dh=sssd_schedule(dc,dev)
 for k in samples:
  R=requests(set_name,k);y=torch.from_numpy(sssd_label(R['lab'],R['age'],R['male'],ext)).to(dev);res=[];g=torch.Generator(device='cpu').manual_seed(C.SAMPLE_SEEDS[k])
  with torch.no_grad():
   for s in range(0,len(y),256):
    yb=y[s:s+256];B=len(yb);x=torch.randn((B,8,1000),generator=g).to(dev)
    for t in range(dh['T']-1,-1,-1):
     eps=net((x,yb,torch.full((B,1),t,device=dev,dtype=torch.float32)))
     x=(x-(1-dh['Alpha'][t])/(1-dh['Alpha_bar'][t]).sqrt()*eps)/dh['Alpha'][t].sqrt()
     if t>0:x=x+dh['Sigma'][t]*torch.randn((B,8,1000),generator=g).to(dev)
    I,ch,F=x[:,0],x[:,1:7],x[:,7];II=.5*I+F;III=-.5*I+F;aVR=-.75*I-.5*F;aVL=.75*I-.5*F   # their generate_four_leads
    x12=torch.cat([I[:,None],II[:,None],ch,III[:,None],aVR[:,None],aVL[:,None],F[:,None]],1)[:,STD12].cpu().numpy()
    res.append(resample_poly(x12,5,1,axis=-1).astype('float32'))
  save(set_name,'SSSD_ECG_finetune' if ext else 'SSSD_ECG_adult_asis',j,k,np.concatenate(res),{'arm':arm,'seed':seed,'checkpoint_pct':ckpt,'noise_seed':C.SAMPLE_SEEDS[k],'set':set_name})
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('step');ap.add_argument('arm',nargs='?');ap.add_argument('--seed',type=int,default=20261028);ap.add_argument('--set',default='gen_val')
 ap.add_argument('--j',type=int,default=0);ap.add_argument('--ckpt',type=int,default=100,choices=[50,75,100]);ap.add_argument('--sampler',default='ddpm',choices=['ddpm','ddim100']);ap.add_argument('--samples',default='0,1,2');a=ap.parse_args()
 ks=[int(v) for v in a.samples.split(',')]
 if a.step=='embed_phrases':embed_phrases()
 elif a.step=='train':train_sssd(a.seed) if a.arm=='sssd_finetune' else train_diffusets(a.arm,a.seed)
 elif a.step=='generate':
  if a.arm.startswith('sssd'):generate_sssd(a.arm,a.set,a.seed,a.j,a.ckpt,ks)
  else:generate_diffusets(a.arm,a.set,a.seed,a.j,a.ckpt,a.sampler,ks)
 else:raise SystemExit(__doc__)
