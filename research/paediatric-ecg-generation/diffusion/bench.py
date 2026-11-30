"""Time forward+backward passes of UNet variants on this machine (batch 32, 8 x 2560)."""
import time,torch
from model import UNet,cond_vector,loss_fn,COND_DIM
dev='mps'
def bench(name,**kw):
 m=UNet(**kw).to(dev);opt=torch.optim.AdamW(m.parameters(),1e-4);x=torch.randn(32,8,2560,device=dev);c=torch.randn(32,COND_DIM,device=dev)
 for i in range(13):
  if i==3:torch.mps.synchronize();t=time.time()
  l=loss_fn(m,x,c);opt.zero_grad();l.backward();opt.step()
 torch.mps.synchronize();print(f'{name:28s} params {sum(p.numel() for p in m.parameters())/1e6:5.1f}M  {(time.time()-t)/10:.3f} s/step',flush=True)
if __name__=='__main__':
 import sys
 for name,kw in [('ch64 stem2',dict(stem=2)),('ch64 stem4',dict(stem=4)),('ch96 stem4 (1,2,3,4)',dict(ch=96,mult=(1,2,3,4),stem=4))]:bench(name,**kw)
 with torch.autocast('mps',dtype=torch.bfloat16):bench('ch64 stem2 bf16 autocast',stem=2)
