"""Generate one sample per gen_val request with a star checkpoint and measure it (Mac; development data).
  /usr/bin/python3 gen_measure_local.py <arm name> <run> <source> <beat guidance>"""
import sys,json
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));sys.path.insert(0,str(HERE))
import common
from common import OUT,SETS,read_csv
from sample_star import generate
from measure_full import measure_array
if __name__=='__main__':
 arm,run,src,bg=sys.argv[1],sys.argv[2],sys.argv[3],float(sys.argv[4]);req=read_csv(SETS/'gen_val/requests.csv');f=OUT/'gen_val_pod1'/arm/'s0_k0.npy';f.parent.mkdir(parents=True,exist_ok=True)
 if not f.exists():x,meta,_=generate(run,req,k=0,source=src,beat_guidance=bg);np.save(f,x.astype('float16'));f.with_suffix('.json').write_text(json.dumps({**meta,'beat_guidance':bg},indent=1))
 if not f.with_suffix('.csv').exists():common.write_csv(f.with_suffix('.csv'),measure_array(np.load(f).astype('float32'),[r['request_id'] for r in req]))
 print('done',arm)
