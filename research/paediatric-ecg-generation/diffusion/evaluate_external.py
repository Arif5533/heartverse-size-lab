"""Evaluate an external (baseline) generator with the unchanged evaluate.py.

A baseline run folder (runs/<name>/) holds generated_external.npy (1004 x 12 x 5000, mV, 500 Hz, in gen_val order)
and external.json ({'name', 'record_ids', 'notes'}). This wrapper puts a stand-in `sample.Generator` in place that
returns those signals, then runs evaluate.main(): measurement, metrics and records.csv are exactly as for A and B.
evaluate.py itself is not modified (it is hash-locked by protocol_seeds.json).

  python3 evaluate_external.py runs/base_vcg
"""
from pathlib import Path
import csv,json,sys,types
import numpy as np
ROOT=Path(__file__).resolve().parent
class Generator:
 def __init__(self,run,device=None):
  self.run=ROOT/run;meta=json.loads((self.run/'external.json').read_text())
  val=[r['record_id'] for r in csv.DictReader((ROOT/'data/real.csv').open()) if r['split']=='gen_val']
  assert meta['record_ids']==val,'external signals must be in gen_val order'
  self.cfg={'arm':'external','name':meta['name']};self.step='ext'
 def generate(self,ages,males,labels,targets=None,tmask=None,seed=0,steps=50,guidance=1.5,batch=64):
  x=np.load(self.run/'generated_external.npy').astype('float32')
  assert x.shape==(len(ages),12,5000) and np.isfinite(x).all(),x.shape
  return x
if __name__=='__main__':
 sys.modules['sample']=types.SimpleNamespace(Generator=Generator)
 sys.path.insert(0,str(ROOT));import evaluate
 evaluate.main()
