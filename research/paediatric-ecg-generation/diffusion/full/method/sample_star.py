"""Generate with the improved arms (A*, B*): rhythm skeleton, clean flag, optional prior-likelihood guidance.

Knowledge sources at generation (what separates the arms):
  'developmental'  B*: targets from the Stage 1 profiles; skeleton from the developmental rhythm model at the
                   drawn heart rate (the heart-rate target and the skeleton agree by construction).
  'population'     B*: NEW targets and rhythm drawn from the population prior (popprior.py); 'population_kde' = its
                   smoothed-bootstrap variant. No individual child is reused.
  'donor'          A*: skeleton of a random real gen_train ECG of the same age band, sex and labels; no targets.
                   B*_donor (run = a B* checkpoint): the same donor's skeleton AND measured targets.
beat_guidance > 0 strengthens premature beats: the prediction is pushed away from the one the model makes when the
same beat times are all marked normal (no retraining). Artifact flag = 0 for every generated ECG. DDIM 50 steps, classifier-free guidance 1.5 (skeleton in both branches).

  from sample_star import generate; x12 = generate('runs_star/B_s0', req, k=0, source='developmental')
  -> (n, 12, 5000) float32 mV at 500 Hz, through the same round trip as every other arm.
"""
import sys,json
from pathlib import Path
import numpy as np,torch
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common
from common import D,LABELS,SAMPLE_SEEDS,TARGET_SEEDS,DONOR_SEEDS,read_csv,num
from model import cond_vector,encode_targets,TARGETS,alpha_sigma
from train_star import SkelUNet,AMPS,AMP_DIM,encode_amps,cond_full
import skeleton as SK
def load(run,dev):
 ck=torch.load(HERE/run/'ema.pt',map_location=dev,weights_only=False);cfg=ck['config'];m=SkelUNet(cond_extra=AMP_DIM if cfg.get('amp_targets') else 0,**cfg['arch']).to(dev).eval();m.load_state_dict(ck['ema']);return m,cfg,int(ck['step'])
def plan(req,k,source,use_targets):
 """Per request: skeleton (4, 2560) and target dict (or None)."""
 skel=[];tg=[];info={'source':source}
 if source=='developmental':
  from targets_full import profile_targets
  T=profile_targets(req,k);rng=np.random.default_rng(TARGET_SEEDS[k]+7)
  for r,t in zip(req,T):
   p,ty=SK.developmental(float(r['age']),float(r['male']),[float(r[l]) for l in LABELS],t['heart_rate_bpm'],rng);skel.append(SK.render(p,ty,0.));tg.append(t)
 elif source.startswith('population'):
  import popprior as PP;rng=np.random.default_rng(TARGET_SEEDS[k]+31);lv=[]
  for r in req:
   t,p,ty,l=PP.draw_request(r,rng,'kde' if source.endswith('kde') else None);skel.append(SK.render(p,ty,0.));tg.append(t);lv.append(l)
  info['fallback_levels']=np.bincount(lv,minlength=3).tolist()
 else:
  R=SK.real();feats=None;rows=None;rng=np.random.default_rng(DONOR_SEEDS[k])
  if use_targets:rows=read_csv(D/'data/real.csv');feats={r['record_id']:r for r in read_csv(D/'data/real_features.csv')}
  for r in req:
   i=SK.donor(r,rng);skel.append(SK.render(R['pos'][i],R['typ'][i],0.))
   if use_targets:f=feats.get(rows[i]['record_id'],{});tg.append({t:(num(f.get(t)) if f.get('ok')=='1' else float('nan')) for t in TARGETS+AMPS})
 return np.stack(skel),(tg if use_targets else None),info
def generate(run,req,k=0,source='developmental',steps=50,guidance=1.5,batch=64,plg=None,dev=None,beat_guidance=0.):
 """plg: None or dict(proxy=callable on model-space x0, mu, L, lam, window, clip) for prior-likelihood guidance."""
 dev=dev or ('cuda' if torch.cuda.is_available() else ('mps' if torch.backends.mps.is_available() else 'cpu'))
 net,cfg,step=load(run,dev);scale=np.array(cfg['lead_scale'],'float32')[None,:,None];useT=cfg['arm']=='B'
 skel,tg,info=plan(req,k,source,useT);n=len(req);T=lambda a:torch.as_tensor(np.asarray(a,'float32'),device=dev)
 age,male,lab=T([float(r['age']) for r in req]),T([float(r['male']) for r in req]),T(common.label_matrix(req))
 tv=tm=av=am=None
 if useT:tv,tm=encode_targets(tg,cfg['target_stats'])
 if cfg.get('amp_targets'):av,am=encode_amps(tg,cfg['amp_stats'])   # sources without amplitude values leave them masked
 out=[];g=torch.Generator(device='cpu').manual_seed(SAMPLE_SEEDS[k]);ts=torch.linspace(1.,0,steps+1,device=dev)
 for s in range(0,n,batch):
  b=slice(s,min(n,s+batch));nb=b.stop-b.start;sk=T(skel[b]);tvb=None if tv is None else T(tv[b]);tmb=None if tm is None else T(tm[b])
  drop={q:torch.ones(nb,dtype=torch.bool,device=dev) for q in ['age','sex','labels','targets']}
  skn=None
  if beat_guidance and float(sk[:,1:3].sum())>0:skn=sk.clone();skn[:,0]=sk[:,0]+sk[:,1]+sk[:,2];skn[:,1:3]=0
  drop['amps']=drop['age'];avb=None if av is None else T(av[b]);amb=None if am is None else T(am[b])
  c=cond_full(age[b],male[b],lab[b],tvb,tmb,avb,amb);u=cond_full(age[b],male[b],lab[b],tvb,tmb,avb,amb,drop);x=torch.randn((nb,8,2560),generator=g).to(dev)
  for i in range(steps):
   t=ts[i].expand(nb);a_,s_=alpha_sigma(ts[i]);an,sn=alpha_sigma(ts[i+1])
   with torch.no_grad():
    vc=net(x,t,c,sk);v=vc
    if guidance!=1:vu=net(x,t,u,sk);v=vu+guidance*(vc-vu)
    if skn is not None:v=v+beat_guidance*(vc-net(x,t,c,skn))   # beat-type guidance: away from 'the same beats, all normal'
   x0=a_*x-s_*v
   if plg and plg['window'][0]<=float(ts[i])<=plg['window'][1]:
    from guide import prior_nll
    with torch.enable_grad():
     z=x0.detach().requires_grad_(True);nll=prior_nll(plg['proxy'](z),plg['mu'][b],plg['L'][b],'density').sum();gr,=torch.autograd.grad(nll,z)
    nrm=gr.flatten(1).norm(dim=1).clamp(min=1e-8).view(-1,1,1);x0=x0-plg['lam']*gr*torch.clamp(plg.get('clip',1.)/nrm,max=1.)
   eps=(x-a_*x0)/s_ if float(s_)>1e-4 else s_*x+a_*v
   x=an*x0+sn*eps
  out.append(x.detach().cpu().numpy()*scale)
 return common.roundtrip(np.concatenate(out)),{'run':run,'checkpoint_step':step,'arm':cfg['arm'],'k':k,**info},skel
