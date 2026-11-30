"""Real training data for the pediatric diffusion generators (shared by arm A and arm B).

Development-partition ZZU records only (Stage 1 split; held-out patients never read), 12 leads, >= 10 s,
min bSQI >= 0.9, ages 1-14. Patients are split again into gen_train (90%) and gen_val (10%) for generator
development and the A-vs-B fidelity comparison. Signals: first 10 s, Stage 1 cleaning (0.5 Hz high-pass, 50 Hz
notch), 8 independent leads (I, II, V1-V6), resampled 500 -> 256 Hz (2560 samples), float16 mV.

  python3 prepare.py            # -> data/real.npz, data/real.csv, data/protocol.json
  python3 prepare.py features   # Stage 1 measurements of every record (used as B's targets and for evaluation)
"""
from pathlib import Path
import csv,json,hashlib,sys,datetime,collections
import numpy as np
from scipy.signal import resample_poly
from multiprocessing import Pool
ROOT=Path(__file__).resolve().parent;S1=ROOT.parent/'age-profiles';Z=ROOT.parent/'adult-to-children/zzu'
sys.path.insert(0,str(S1))
from select_cohort import codes,min_bsqi
import features as F
DATA=ROOT/'data';DATA.mkdir(exist_ok=True)
FS=256;N=2560;IND=[0,1,6,7,8,9,10,11];LEADS8=['I','II','V1','V2','V3','V4','V5','V6']
RHYTHM={'A1':'normal','C21':'sinus_tachycardia','C22':'sinus_bradycardia','C23':'sinus_arrhythmia','D30':'pac','F60':'pvc'}
LABELS=list(RHYTHM.values())+['other_findings']
SALT='heartverse-generator-val-20261028';VAL=0.1
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def gen_split(pid):return 'gen_val' if int(hashlib.sha256((SALT+pid).encode()).hexdigest()[:8],16)/2**32<VAL else 'gen_train'
def load(r):
 try:
  x=F.load(r['path'])
  x=np.stack([F.clean(s) for s in x])[IND];x=resample_poly(x,64,125,axis=1)[:,:N]
  assert x.shape==(8,N) and np.isfinite(x).all();return x.astype('float16')
 except Exception as e:return None
def main():
 split=dict(csv.reader((S1/'cohort/patient_split.csv').open()));rows=[]
 for r in csv.DictReader((Z/'AttributesDictionary.csv').open()):
  d=int(r['Age'].rstrip('d'))
  if split[r['Patient_ID']]!='development' or r['Lead']!='12' or int(r['Sampling_point'])<5000 or not 365<=d<15*365.25 or min_bsqi(r['bSQI'])<.9:continue
  base={c.split('+')[0] for c in codes(r['AHA_code'])}
  rows.append({'record_id':r['ECG_ID'],'patient_id':r['Patient_ID'],'path':r['Filename'],'age':d/365.25,'male':int(r['Gender'].strip("'")=='Male'),
   'split':gen_split(r['Patient_ID']),**{n:int(c in base) for c,n in RHYTHM.items()},'other_findings':int(bool(base-set(RHYTHM))),'aha':';'.join(sorted(base))})
 with Pool(8) as p:X=p.map(load,rows,chunksize=16)
 keep=[i for i,x in enumerate(X) if x is not None];unreadable=len(rows)-len(keep);rows=[rows[i] for i in keep];X=np.stack([X[i] for i in keep])
 np.savez(DATA/'real.npz',x=X)
 with (DATA/'real.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 tr=np.array([r['split']=='gen_train' for r in rows]);scale=np.sqrt((X[tr].astype('float32')**2).mean((0,2)))  # per-lead RMS, gen_train only
 prot={'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source':'ZZU development partition (../age-profiles/cohort/patient_split.csv); held-out patients excluded',
  'inclusion':'12-lead, >=10 s, min bSQI>=0.9, 1<=age<15 y, all records of included patients','generator_split':f'sha256(salt+patient_id) < {VAL} -> gen_val; salt {SALT}',
  'signal':f'first 10 s, Stage 1 clean (0.5 Hz HP + 50 Hz notch), leads {LEADS8}, 500->{FS} Hz, {N} samples, mV','labels':LABELS,'lead_rms_mv_gen_train':scale.round(5).tolist(),
  'counts':{s:{'records':int(sum(r['split']==s for r in rows)),'patients':len({r['patient_id'] for r in rows if r['split']==s}),**{l:int(sum(r[l] for r in rows if r['split']==s)) for l in LABELS}} for s in ('gen_train','gen_val')},
  'unreadable':unreadable,'sha256':{p.name:sha(p) for p in [Path(__file__),DATA/'real.csv']}}
 (DATA/'protocol.json').write_text(json.dumps(prot,indent=1));print(json.dumps(prot['counts'],indent=1),'lead RMS',scale.round(3))
def measure_all():
 rows=list(csv.DictReader((DATA/'real.csv').open()))
 with Pool(8) as p:res=p.map(F.measure,rows,chunksize=8)
 feats=[f for f,_ in res];keys=list(dict.fromkeys(k for f in feats for k in f))
 with (DATA/'real_features.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(feats)
 print('measured',sum(f['ok'] for f in feats),'of',len(feats))
if __name__=='__main__':measure_all() if len(sys.argv)>1 and sys.argv[1]=='features' else main()
