"""Prior-likelihood guidance (PLG): developmental knowledge as guidance toward a *region*, not a point (method dev).

Sampling is the model's own DDIM + classifier-free guidance (model.sample), with one extra step inside a time
window: the predicted clean ECG x0 is nudged along the gradient of the developmental prior log-density of its
proxy-measured features,
    x0 <- x0 - lam * grad_x0 [ 0.5 * || L^-1 (f(x0) - mu) ||^2 ]      (per-sample gradient clipped to norm `clip`)
then the step continues from the corrected x0. Only the small proxy network is differentiated (no backprop through
the diffusion model). Variants for ablation:
    mode='density'  prior N(mu, L L^T) per request (the method)
    mode='point'    pull toward ONE target drawn from the prior per sample (what per-sample conditioning does)
The base model can be A28 (never sees targets) or B.
"""
import torch
from model import alpha_sigma
def prior_nll(f,mu,L,mode,point=None):
 if mode=='density':z=torch.linalg.solve_triangular(L,(f-mu).unsqueeze(-1),upper=False).squeeze(-1);return .5*(z**2).sum(-1)
 return .5*((f-point)**2).sum(-1)   # point target in the same standardised space
def sample_plg(model,cond,uncond,shape,proxy,mu,L,lam=.5,mode='density',point=None,window=(.1,.7),clip=1.,steps=50,guidance=1.5,generator=None):
 dev=cond.device;ts=torch.linspace(1.,0,steps+1,device=dev).clamp(min=0);x=torch.randn(shape,generator=generator).to(dev)
 for i in range(steps):
  t=ts[i].expand(shape[0]);a,s=alpha_sigma(ts[i]);an,sn=alpha_sigma(ts[i+1])
  with torch.no_grad():
   v=model(x,t,cond)
   if guidance!=1:vu=model(x,t,uncond);v=vu+guidance*(v-vu)
  x0=a*x-s*v
  if lam>0 and window[0]<=float(ts[i])<=window[1]:
   with torch.enable_grad():
    z=x0.detach().requires_grad_(True);nll=prior_nll(proxy(z),mu,L,mode,point).sum();g,=torch.autograd.grad(nll,z)
   n=g.flatten(1).norm(dim=1).clamp(min=1e-8).view(-1,1,1);g=g*torch.clamp(clip/n,max=1.)
   x0=x0-lam*g
  eps=(x-a*x0)/s.clamp(min=1e-4) if float(s)>1e-4 else s*x+a*v
  x=an*x0+sn*eps
 return x.detach()
