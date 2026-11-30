"""Generate the improved arms for a request set, in the same layout as generate_full.py.

  python3 gen_star.py --set gen_val --arm Bstar       --run runs_star/B_s0 --j 0 [--samples 0,1,2] [--n 16]
  python3 gen_star.py --set gen_val --arm Astar       --run runs_star/A_s0 --j 0
  python3 gen_star.py --set gen_val --arm Bstar_donor --run runs_star/B_s0 --j 0

  Bstar        B* checkpoint, developmental targets + developmental rhythm skeleton
  Astar        A* checkpoint, donor rhythm skeleton, no targets (no developmental knowledge)
  Bstar_donor  B* checkpoint, one real donor's skeleton and measured targets (no developmental model)
  Bstar_pop    B* checkpoint, targets and rhythm from the population prior (popprior.py)
  Bamp_pop     B* checkpoint trained with amplitude targets (--amps), population prior, beat-type guidance 1.0
Output: ../out/<set>/<arm>/s<j>_k<k>.npy (float16, n x 12 x 5000 mV at 500 Hz) + .json. Hold-out and external
sets refuse to run before the protocol is locked and registered.
"""
import argparse,json,sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common
from common import OUT,SETS,read_csv,require_lock
from sample_star import generate
SRC={'Bstar':'developmental','Astar':'donor','Bstar_donor':'donor','Bstar_pop':'population','Bamp_pop':'population'}
BEAT_GUIDANCE={'Bamp_pop':1.0}   # population-prior arms from Nov 30 2026 use beat-type guidance 1.0
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--set',required=True);ap.add_argument('--arm',required=True,choices=list(SRC));ap.add_argument('--run',required=True)
 ap.add_argument('--j',type=int,default=0);ap.add_argument('--samples',default='0,1,2');ap.add_argument('--n',type=int,default=0);a=ap.parse_args()
 require_lock(a.set);req=read_csv(SETS/a.set/'requests.csv');req=req[:a.n] if a.n else req
 out=OUT/(f'{a.set}_smoke{a.n}' if a.n else a.set)/a.arm;out.mkdir(parents=True,exist_ok=True)
 for k in [int(v) for v in a.samples.split(',')]:
  f=out/f's{a.j}_k{k}.npy'
  if f.exists():print('exists',f);continue
  x,meta,_=generate(a.run,req,k=k,source=SRC[a.arm],beat_guidance=BEAT_GUIDANCE.get(a.arm,0.));meta['beat_guidance']=BEAT_GUIDANCE.get(a.arm,0.);assert np.isfinite(x).all()
  if (a.arm=='Astar')!=(meta['arm']=='A'):raise SystemExit(f"arm {a.arm} needs a {'A' if a.arm=='Astar' else 'B'}* checkpoint, got {meta['arm']}")
  np.save(f,x.astype('float16'));f.with_suffix('.json').write_text(json.dumps({**meta,'set':a.set,'arm_name':a.arm,'j':a.j,'n':len(req)},indent=1));print('saved',f,x.shape,flush=True)
