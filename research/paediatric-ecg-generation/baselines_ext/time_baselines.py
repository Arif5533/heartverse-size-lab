"""Timing test for the three baselines on one GPU, with random inputs shaped like our data (no patient data).
Measures seconds per training step at the published settings and at our resolution.
  python time_baselines.py sssd|diffusets|sediff     (run from experiments/baselines_ext on the pod)
Prints one JSON line per configuration."""
import json,sys,time,os
import torch,torch.nn as nn
ROOT=os.path.dirname(os.path.abspath(__file__));dev='cuda'
def bench(step,warm=5,n=30):
 for _ in range(warm):step()
 torch.cuda.synchronize();t=time.time()
 for _ in range(n):step()
 torch.cuda.synchronize();return (time.time()-t)/n
def report(**k):k['max_mem_gb']=round(torch.cuda.max_memory_allocated()/1e9,2);print(json.dumps(k),flush=True);torch.cuda.reset_peak_memory_stats()
which=sys.argv[1]
if which=='sssd':
 sys.path.insert(0,os.path.join(ROOT,'SSSD-ECG/src/sssd'))
 from models.SSSD_ECG import SSSD_ECG
 from utils.util import calc_diffusion_hyperparams,training_loss_label
 import re;cfg=json.loads(re.sub(r',(\s*[}\]])',r'\1',open(os.path.join(ROOT,'SSSD-ECG/src/sssd/config/config_SSSD_ECG.json')).read()))  # file has trailing commas
 dh=calc_diffusion_hyperparams(**cfg['diffusion_config'])
 for k in dh:
  if k!='T':dh[k]=dh[k].to(dev)
 for L,note in ((1000,'published: 100 Hz, 1000 samples'),(2560,'ours: 256 Hz, 2560 samples')):
  wc=dict(cfg['wavenet_config']);wc['s4_lmax']=L;wc['label_embed_classes']=9  # 7 rhythm labels + age + sex
  net=SSSD_ECG(**wc).to(dev);opt=torch.optim.Adam(net.parameters(),lr=2e-4)
  X=(torch.randn(8,8,L,device=dev),torch.rand(8,9,device=dev))
  def step():
   loss=training_loss_label(net,nn.MSELoss(),X,dh);opt.zero_grad();loss.backward();opt.step()
  s=bench(step,n=20);report(model='SSSD-ECG',setting=note,batch=8,sec_per_step=s,params_m=round(sum(p.numel() for p in net.parameters())/1e6,1),
   published_steps=100000,hours_published_steps=round(s*100000/3600,2))
  del net,opt
else:
 sys.path.insert(0,os.path.join(ROOT,'DiffuSETS' if which=='diffusets' else 'SE-Diff'))
 from vae.vae_model import VAE_Encoder,VAE_Decoder
 enc,dec=VAE_Encoder().to(dev),VAE_Decoder().to(dev);opt=torch.optim.AdamW(list(enc.parameters())+list(dec.parameters()),lr=1e-4)
 for L,note in ((1024,'published: ~102 Hz, 1024 samples'),(2560,'ours: 256 Hz, 2560 samples')):
  x=torch.randn(32,L,12,device=dev)  # this VAE takes (B, L, leads)
  def step():
   z,mu,lv=enc(x,torch.randn(32,4,L//8,device=dev));y=dec(z);n=min(y.shape[1],L);loss=((y[:,:n]-x[:,:n])**2).mean()+1e-6*(-0.5*(1+lv-mu**2-lv.exp())).mean();opt.zero_grad();loss.backward();opt.step()
  try:
   s=bench(step,n=20);report(model=which,part='VAE (must be retrained on ZZU)',setting=note,batch=32,sec_per_step=s,
    hours_100_epochs=round(s*100*(8532/32)/3600,2))
  except Exception as e:print(json.dumps({'model':which,'part':'VAE','setting':note,'error':str(e)[:300]}),flush=True)
 del enc,dec,opt;torch.cuda.empty_cache()
 if which=='diffusets':from unet.unet_conditional import ECGconditional;D=8192;B=2048;epochs=200
 else:from unet.conditional_unet import ECGconditional;from vae.vae_model import MiniDecoderMSE;D=1536;B=4096;epochs=200
 for Llat,note in ((128,'published latent 4x128'),(320,'ours latent 4x320')):
  unet=ECGconditional(1000,kernel_size=7,num_levels=7,n_channels=4,text_embed_dim=D).to(dev);params=list(unet.parameters())
  if which=='sediff':mini=MiniDecoderMSE(target_len=61,z_channels=4,base=128).to(dev);params+=list(mini.parameters())
  opt=torch.optim.AdamW(params,lr=1e-4)
  for b in (B,B//2,B//4,B//8,B//16):
   try:
    xt=torch.randn(b,4,Llat,device=dev);t=torch.randint(1,999,(b,),device=dev);te=torch.randn(b,1,D,device=dev)
    cond={k:torch.rand(b,1,1,device=dev) for k in ('gender','age','heart rate')}
    def step():
     out=unet(xt,t,te,cond);loss=((out-xt)**2).mean()
     if which=='sediff':loss=loss+mini(out).float().pow(2).mean()  # proxy for the simulator loss: decoder pass on every step
     opt.zero_grad();loss.backward();opt.step()
    s=bench(step,n=10);steps=epochs*-(-8532//b)
    report(model=which,part='diffusion U-Net'+(' + mini decoder (simulator-loss proxy)' if which=='sediff' else ''),setting=note,batch=b,sec_per_step=s,
     published_epochs=epochs,steps=steps,hours=round(s*steps/3600,3));break
   except torch.cuda.OutOfMemoryError:torch.cuda.empty_cache();print(json.dumps({'model':which,'batch':b,'note':'out of memory, halving'}),flush=True)
   except Exception as e:print(json.dumps({'model':which,'part':'U-Net','setting':note,'error':str(e)[:300]}),flush=True);break
  del unet,opt;torch.cuda.empty_cache()
