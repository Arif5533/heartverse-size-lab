"""Conditional 1D U-Net diffusion model shared by generator arms A and B.

Diffusion: variance-preserving cosine schedule in continuous time (alpha=cos(pi t/2), sigma=sin(pi t/2)),
v-prediction, deterministic DDIM sampling with classifier-free guidance.

Conditioning groups (each with a presence bit, each dropped independently during training for guidance):
  age      log age, Fourier features
  sex      +-1
  labels   7 binary rhythm/finding labels (prepare.LABELS)
  targets  Stage 1 measurements (heart rate, PR, P, QRS, QT, axes as sin/cos) with a per-value mask.
Arm A never receives targets (presence 0 everywhere); arm B does. Everything else is identical, so A and B
differ only in what B is told and in B's simulator pretraining.
"""
import math
import numpy as np
import torch
from torch import nn
import torch.nn.functional as Fn
TARGETS=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms','qrs_axis_deg','t_axis_deg','p_axis_deg']
AXES={'qrs_axis_deg','t_axis_deg','p_axis_deg'};N_LABELS=7;N_TARGET=len(TARGETS)+len(AXES)  # axes -> sin, cos
COND_DIM=(16+1)+(2+1)+(N_LABELS+1)+(2*N_TARGET+1)  # each group: values + presence bit
def encode_targets(rows,stats):
 """rows: dicts of Stage 1 measurements -> (values, mask) arrays, normalised with gen_train mean/sd; NaN -> masked."""
 v=np.zeros((len(rows),N_TARGET),'float32');m=np.zeros_like(v)
 for i,r in enumerate(rows):
  j=0
  for k in TARGETS:
   x=float(r.get(k,'nan') or 'nan') if not isinstance(r.get(k),float) else r[k]
   if k in AXES:
    if np.isfinite(x):v[i,j]=np.sin(np.radians(x));v[i,j+1]=np.cos(np.radians(x));m[i,j:j+2]=1
    j+=2
   else:
    if np.isfinite(x):v[i,j]=(np.log(x)-stats[k][0])/stats[k][1];m[i,j]=1
    j+=1
 return v,m
def cond_vector(age,male,labels,targets=None,tmask=None,drop=None):
 """Build the conditioning tensor. drop: dict group->bool tensor (True = drop) used for guidance training."""
 B=age.shape[0];dev=age.device;z=torch.zeros(B,1,device=dev);o=torch.ones(B,1,device=dev)
 la=((torch.log(age)-math.log(1))/(math.log(15)-math.log(1)))*2-1;f=torch.arange(1,9,device=dev)*math.pi/2
 af=torch.cat([torch.sin(la[:,None]*f),torch.cos(la[:,None]*f)],1)
 if targets is None:targets=torch.zeros(B,N_TARGET,device=dev);tmask=torch.zeros(B,N_TARGET,device=dev)
 g={'age':(af,o),'sex':(torch.stack([male*2-1,torch.zeros_like(male)],1),o),'labels':(labels*2-1,o),'targets':(torch.cat([targets*tmask,tmask],1),(tmask.sum(1,keepdim=True)>0).float())}
 parts=[]
 for name,(val,pres) in g.items():
  keep=pres if drop is None or name not in drop else pres*(~drop[name]).float()[:,None]
  parts+=[val*keep,keep]
 return torch.cat(parts,1)
class Res(nn.Module):
 def __init__(s,i,o,e):
  super().__init__();s.n1=nn.GroupNorm(8,i);s.c1=nn.Conv1d(i,o,7,padding=3);s.e=nn.Linear(e,2*o);s.n2=nn.GroupNorm(8,o);s.c2=nn.Conv1d(o,o,7,padding=3);s.skip=nn.Conv1d(i,o,1) if i!=o else nn.Identity()
  nn.init.zeros_(s.c2.weight);nn.init.zeros_(s.c2.bias)
 def forward(s,x,e):
  h=s.c1(Fn.silu(s.n1(x)));sc,sh=s.e(e)[:,:,None].chunk(2,1);h=s.n2(h)*(1+sc)+sh;return s.skip(x)+s.c2(Fn.silu(h))
class Attn(nn.Module):
 def __init__(s,c,heads=4):super().__init__();s.n=nn.GroupNorm(8,c);s.a=nn.MultiheadAttention(c,heads,batch_first=True)
 def forward(s,x):h=s.n(x).transpose(1,2);return x+s.a(h,h,h,need_weights=False)[0].transpose(1,2)
class UNet(nn.Module):
 def __init__(s,ch=64,mult=(1,2,4,4),leads=8,emb=256,stem=1):
  """stem: stride of the input convolution (1 = full resolution); the output is upsampled back by a transposed convolution."""
  super().__init__();s.t=nn.Sequential(nn.Linear(64,emb),nn.SiLU(),nn.Linear(emb,emb));s.c=nn.Sequential(nn.Linear(COND_DIM,emb),nn.SiLU(),nn.Linear(emb,emb))
  s.inp=nn.Conv1d(leads,ch,7,padding=3) if stem==1 else nn.Conv1d(leads,ch,2*stem,stride=stem,padding=stem//2);chs=[ch*m for m in mult];s.down=nn.ModuleList();s.up=nn.ModuleList();c=ch;skips=[c]
  for i,co in enumerate(chs):
   s.down.append(nn.ModuleList([Res(c,co,emb),Res(co,co,emb),nn.Conv1d(co,co,4,stride=2,padding=1) if i<len(chs)-1 else nn.Identity()]));c=co;skips.append(c)
  s.mid=nn.ModuleList([Res(c,c,emb),Attn(c),Res(c,c,emb)])
  for i,co in reversed(list(enumerate(chs))):
   s.up.append(nn.ModuleList([Res(c+skips.pop(),co,emb),Res(co,co,emb),nn.Upsample(scale_factor=2,mode='nearest') if i>0 else nn.Identity()]));c=co
  head=[] if stem==1 else [nn.GroupNorm(8,c),nn.SiLU(),nn.ConvTranspose1d(c,c,2*stem,stride=stem,padding=stem//2)]
  s.out=nn.Sequential(*head,nn.GroupNorm(8,c),nn.SiLU(),nn.Conv1d(c,leads,7,padding=3));nn.init.zeros_(s.out[-1].weight);nn.init.zeros_(s.out[-1].bias)
 def forward(s,x,t,cond):
  f=torch.exp(torch.linspace(0,math.log(1000),32,device=x.device));a=t[:,None]*1000/f[None]
  e=s.t(torch.cat([a.sin(),a.cos()],1))+s.c(cond);h=s.inp(x);hs=[h]
  for r1,r2,dn in s.down:h=r2(r1(h,e),e);hs.append(h);h=dn(h)
  h=s.mid[2](s.mid[1](s.mid[0](h,e)),e)
  for r1,r2,upm in s.up:h=r2(r1(torch.cat([h,hs.pop()],1),e),e);h=upm(h)
  return s.out(h)
def alpha_sigma(t):return torch.cos(t*math.pi/2),torch.sin(t*math.pi/2)
def loss_fn(model,x0,cond):
 t=torch.rand(x0.shape[0],device=x0.device)*(1-2e-3)+1e-3;a,s=alpha_sigma(t);a=a[:,None,None];s=s[:,None,None]
 eps=torch.randn_like(x0);xt=a*x0+s*eps;v=a*eps-s*x0;return Fn.mse_loss(model(xt,t,cond),v)
@torch.no_grad()
def sample(model,cond,uncond,shape,steps=50,guidance=1.5,generator=None,x_init=None,t_start=1.):
 """DDIM (eta=0) with classifier-free guidance. x_init/t_start start from a noised input (used by arm B variants)."""
 dev=cond.device;ts=torch.linspace(t_start,0,steps+1,device=dev).clamp(min=0)
 if x_init is None:x=torch.randn(shape,device=dev,generator=generator)
 else:
  a,s=alpha_sigma(torch.tensor(t_start,device=dev));x=a*x_init+s*torch.randn(shape,device=dev,generator=generator)
 for i in range(steps):
  t=ts[i].expand(shape[0]);a,s=alpha_sigma(ts[i]);an,sn=alpha_sigma(ts[i+1])
  v=model(x,t,cond)
  if guidance!=1:vu=model(x,t,uncond);v=vu+guidance*(v-vu)
  x0=a*x-s*v;eps=s*x+a*v;x=an*x0+sn*eps
 return x
def limb_from_8(x8):
 """8 independent leads (I, II, V1..V6) -> 12 standard leads via Einthoven/Goldberger identities."""
 I,II=x8[...,0,:],x8[...,1,:];return np.concatenate([np.stack([I,II,II-I,-(I+II)/2,I-II/2,II-I/2],-2),x8[...,2:,:]],-2)
