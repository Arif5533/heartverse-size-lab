"""Generate 12-lead ECGs from a trained arm.

  from sample import Generator
  g = Generator('runs/A')                       # loads the EMA weights
  x = g.generate(ages, males, labels, seed=0)   # -> (n, 12, 5000) mV at 500 Hz, 10 s

labels: (n, 7) binary array over train.LABELS. Unconditional branch for guidance = every group dropped.
"""
from pathlib import Path
import json
import numpy as np,torch
from scipy.signal import resample_poly
from model import UNet,cond_vector,sample,limb_from_8
ROOT=Path(__file__).resolve().parent
class Generator:
 def __init__(self,run,device=None):
  self.dev=device or ('cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu'));ck=torch.load(ROOT/run/'ema.pt',map_location=self.dev,weights_only=False)
  self.cfg=ck['config'];self.model=UNet(**self.cfg.get('arch',{})).to(self.dev).eval();self.model.load_state_dict(ck['ema']);self.step=ck['step']
  self.scale=np.array(json.loads((ROOT/'data/protocol.json').read_text())['lead_rms_mv_gen_train'],'float32')[None,:,None]
 def generate(self,ages,males,labels,targets=None,tmask=None,seed=0,steps=50,guidance=1.5,batch=64):
  out=[];g=torch.Generator(device='cpu').manual_seed(seed)
  for s in range(0,len(ages),batch):
   t=lambda a:torch.as_tensor(np.asarray(a[s:s+batch],'float32'),device=self.dev)
   n=len(ages[s:s+batch]);tv=None if targets is None else t(targets);tm=None if tmask is None else t(tmask)
   cond=cond_vector(t(ages),t(males),t(labels),tv,tm);drop={k:torch.ones(n,dtype=torch.bool,device=self.dev) for k in ['age','sex','labels','targets']}
   unc=cond_vector(t(ages),t(males),t(labels),tv,tm,drop);z=torch.randn((n,8,2560),generator=g).to(self.dev)
   x=sample(self.model,cond,unc,(n,8,2560),steps=steps,guidance=guidance,x_init=z,t_start=1.)
   out.append(x.cpu().numpy()*self.scale)
  x8=np.concatenate(out);x12=limb_from_8(x8);return resample_poly(x12,125,64,axis=-1)[...,:5000].astype('float32')
