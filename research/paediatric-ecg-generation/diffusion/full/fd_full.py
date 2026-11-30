"""Embedding-based measures: the primary endpoint (age-conditional Fréchet distance) and precision/recall/density/coverage.

Encoders (protocol primary_endpoint.encoder):
  'ecgfm'     ECG-FM pretrained checkpoint (fairseq-signals; runs on the pod, see embed_ecgfm). 768-d.
  'ptbxl_cnn' sensitivity encoder: the frozen PTB-XL older-adult CNN (external-young-adult/frozen, seed 17),
              input 12 x 1000 at 100 Hz, per-lead centred, divided by its source-training scale; embedding = the
              128-d [mean, max] pooled features its head reads. Trained without any ZZU data.
Every ECG (real after the round trip, generated as produced) goes through exactly the same encoder steps.

Fréchet distance: PCA to 32 dimensions fitted on real gen_train embeddings only; within each age band, FD between
the generated and real embeddings of the requests in that band; the endpoint is the equal-weight mean over the 4
bands. Bootstrap replicates recompute FD on the resampled requests.
PRDC (k = 5, Naeem et al. 2020) per band in the same PCA space; per-record indicators are computed once on the full
sets and their means are bootstrapped (precision, density: generated records; recall, coverage: real records).

  /usr/bin/python3 fd_full.py embed ptbxl_cnn <signals.npy> <out.npy>
"""
import sys
import numpy as np
from scipy import linalg
from scipy.signal import resample_poly
import common
from common import EXP
PCA_DIM=32;K_PRDC=5
def _ptbxl_model():
 import torch;sys.path.insert(0,str(EXP/'external-young-adult/frozen'));from model_definition import ECGNet
 m=ECGNet();sd=torch.load(EXP/'external-young-adult/frozen/source_17.pt',map_location='cpu',weights_only=False)
 m.load_state_dict(sd['model'] if isinstance(sd,dict) and 'model' in sd else sd);return m.eval()
def embed_ptbxl(x,batch=256):
 import torch
 m=_ptbxl_model();scale=np.load(EXP/'external-young-adult/frozen/source_training_scale.npy').astype('float32');out=[]
 with torch.no_grad():
  for s in range(0,len(x),batch):
   z=resample_poly(np.asarray(x[s:s+batch],'float32'),1,5,axis=-1).astype('float32');z-=z.mean(-1,keepdims=True);z/=scale
   f=m.features(torch.from_numpy(z));out.append(torch.cat([f.mean(-1),f.amax(-1)],1).numpy())
 return np.concatenate(out).astype('float32')
def embed_ecgfm(x,checkpoint,batch=64,device='cuda'):
 """ECG-FM (pod only; fairseq-signals installed). Authors' pipeline: 12 leads I..V6, 500 Hz, per-lead z-score,
 two non-overlapping 5 s segments; embedding = mean over time of encoder_out ignoring zeros; averaged over segments.
 UNTESTED until the pod run: the first pod step checks it on 40 gen_val ECGs against the authors' quickstart."""
 import torch
 from fairseq_signals.models import build_model_from_checkpoint
 model=build_model_from_checkpoint(checkpoint_path=checkpoint).to(device).eval();out=[]
 with torch.no_grad():
  for s in range(0,len(x),batch):
   z=np.asarray(x[s:s+batch],'float32');z=(z-z.mean(-1,keepdims=True))/np.maximum(z.std(-1,keepdims=True),1e-6)
   segs=[z[...,:2500],z[...,2500:5000]];embs=[]
   for seg in segs:
    o=model(source=torch.from_numpy(seg).to(device),padding_mask=None,features_only=True)['encoder_out']
    embs.append((o.sum(1)/(o!=0).sum(1).clamp(min=1)).cpu().numpy())
   out.append(np.mean(embs,0))
 return np.concatenate(out).astype('float32')
class PCA:
 def __init__(self,ref,dim=PCA_DIM):
  ref=np.asarray(ref,'float64');self.mu=ref.mean(0);u,s,vt=np.linalg.svd(ref-self.mu,full_matrices=False);self.w=vt[:dim].T;self.explained=float((s[:dim]**2).sum()/(s**2).sum())
 def __call__(self,e):return (np.asarray(e,'float64')-self.mu)@self.w
def frechet(a,b):
 mu1,mu2=a.mean(0),b.mean(0);s1,s2=np.cov(a,rowvar=False),np.cov(b,rowvar=False)
 cs=np.real(linalg.sqrtm(s1@s2))
 return float(((mu1-mu2)**2).sum()+np.trace(s1)+np.trace(s2)-2*np.trace(cs))
def age_fd(Eg,Er,I,idx):
 """Primary endpoint: mean over age bands of FD(generated, real) in PCA space. Eg, Er: (n, 32) aligned with requests."""
 out=[]
 for _,_,b in common.BANDS:
  ib=idx[I['band'][idx]==b]
  if len(ib)>PCA_DIM:out.append(frechet(Eg[ib],Er[ib]))
 return float(np.mean(out))
def _knn_radius(A,k):
 d=np.sqrt(((A[:,None,:]-A[None,:,:])**2).sum(-1));return np.sort(d,1)[:,k]   # column 0 is the point itself
def prdc_indicators(Eg,Er,I):
 """Per-record PRDC indicators within age bands: precision/density per generated record, recall/coverage per real."""
 n=len(Eg);ind={k:np.full(n,np.nan) for k in ('precision','density','recall','coverage')}
 for _,_,b in common.BANDS:
  ib=np.where(I['band']==b)[0]
  if len(ib)<=K_PRDC:continue
  R,G=Er[ib],Eg[ib];rr,rg=_knn_radius(R,K_PRDC),_knn_radius(G,K_PRDC)
  dgr=np.sqrt(((G[:,None,:]-R[None,:,:])**2).sum(-1))   # generated x real
  inside=dgr<rr[None,:]
  ind['precision'][ib]=inside.any(1);ind['density'][ib]=inside.sum(1)/K_PRDC
  ind['recall'][ib]=(dgr.T<rg[None,:]).any(1);ind['coverage'][ib]=(dgr.min(0)<rr)
 return ind
if __name__=='__main__':
 if sys.argv[1]=='embed':
  enc,src,dst=sys.argv[2:5];x=np.load(src,mmap_mode='r')
  if enc!='ptbxl_cnn':raise SystemExit('ECG-FM embeddings are computed on the pod (embed_ecgfm)')
  np.save(dst,embed_ptbxl(x));print(dst,'saved')
