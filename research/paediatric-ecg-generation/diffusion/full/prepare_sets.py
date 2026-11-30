"""Build the request sets and their real reference signals (8 leads, 256 Hz, float16 mV) for the full study.

  /usr/bin/python3 prepare_sets.py gen_val          # development set (smoke tests, baseline tuning)
  /usr/bin/python3 prepare_sets.py holdout          # ZZU 20% hold-out: refuses unless the protocol is locked + registered
  /usr/bin/python3 prepare_sets.py external         # ecg-arrhythmia children 1-14, sinus-only labels: same guard
  /usr/bin/python3 prepare_sets.py loader-test 20   # checks the external loader on ADULT external records only

Output in sets/<name>/: requests.csv (one row per real ECG = one generation request), real8.npy, excluded.csv,
manifest.json. Signal processing is diffusion/prepare.py's load(): first 10 s, Stage 1 clean (0.5 Hz high-pass,
50 Hz notch), leads I, II, V1-V6, 500 -> 256 Hz. Generation requests carry age, sex and labels only.
"""
import sys,json,hashlib,datetime,re,glob
from pathlib import Path
import numpy as np
from multiprocessing import Pool
from common import D,EXP,SETS,LABELS,band,read_csv,write_csv,require_lock
sys.path.insert(0,str(D))
import prepare as PR   # diffusion/prepare.py: load(), RHYTHM, cohort helpers (unchanged, hash-pinned)
from select_cohort import codes,min_bsqi
ZZU=EXP/'adult-to-children/zzu';EXT=EXP/'external-young-adult/data'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def zzu_rows(partition):
 split=dict(PR.csv.reader((PR.S1/'cohort/patient_split.csv').open()));rows=[]
 for r in read_csv(ZZU/'AttributesDictionary.csv'):
  d=int(r['Age'].rstrip('d'))
  if split[r['Patient_ID']]!=partition or r['Lead']!='12' or int(r['Sampling_point'])<5000 or not 365<=d<15*365.25 or min_bsqi(r['bSQI'])<.9:continue
  base={c.split('+')[0] for c in codes(r['AHA_code'])}
  rows.append({'record_id':r['ECG_ID'],'patient_id':r['Patient_ID'],'path':r['Filename'],'age':d/365.25,'male':int(r['Gender'].strip("'")=='Male'),
   **{n:int(c in base) for c,n in PR.RHYTHM.items()},'other_findings':int(bool(base-set(PR.RHYTHM))),'aha':';'.join(sorted(base))})
 return rows
def ext_codes():
 m={r['﻿Acronym Name']:r['Snomed_CT'] for r in read_csv(EXT/'metadata/ConditionNames_SNOMED-CT.csv')}
 return {m[a]:a for a in ('SR','ST','SA','SB')}
def ext_header(f):
 t=open(f).read();g=lambda k:(re.search(rf'#\s*{k}:\s*(\S+)',t) or [None,None])[1]
 try:age=float(g('Age'))
 except (TypeError,ValueError):age=float('nan')
 return {'age':age,'sex':g('Sex'),'dx':(g('Dx') or '').split(',')}
def external_rows(adults_only=False):
 sinus=ext_codes();rows=[];ineligible=0
 for f in sorted(glob.glob(str(EXT/'WFDBRecords/**/*.hea'),recursive=True)):
  h=ext_header(f);rid=Path(f).stem
  if adults_only:
   if h['age']>=20 and Path(f[:-4]+'.mat').exists():rows.append({'record_id':rid,'patient_id':rid,'path':f[:-4],'age':h['age'],'male':int(h['sex']=='Male')})
   continue
  if not (1<=h['age']<15) or not h['dx'] or not set(h['dx'])<=set(sinus):ineligible+=1;continue
  rows.append({'record_id':rid,'patient_id':rid,'path':f[:-4],'age':h['age'],'male':int(h['sex']=='Male'),
   **{l:int(l=='normal') for l in LABELS},'source_dx':';'.join(sorted(sinus[c] for c in h['dx']))})
 return rows
def load_ext(r):
 x=PR.load(r)
 if x is None:return None,'unreadable or non-finite'
 if (np.ptp(x.astype('float32'),axis=1)<.02).any():return None,'flat lead (peak-to-peak < 0.02 mV)'
 return x,''
def load_zzu(r):
 x=PR.load(r);return (x,'') if x is not None else (None,'unreadable or non-finite')
def build(name,rows,loader,source):
 out=SETS/name;out.mkdir(parents=True,exist_ok=True)
 with Pool(8) as p:res=p.map(loader,rows,chunksize=16)
 keep=[i for i,(x,_) in enumerate(res) if x is not None]
 exc=[{'record_id':rows[i]['record_id'],'reason':why} for i,(x,why) in enumerate(res) if x is None]
 req=[{**{k:v for k,v in rows[i].items() if k!='path'},'request_id':f'{name}_{j:05d}','band':band(float(rows[i]['age']))} for j,i in enumerate(keep)]
 np.save(out/'real8.npy',np.stack([res[i][0] for i in keep]).astype('float16'))
 write_csv(out/'requests.csv',req,['request_id','record_id','patient_id','age','male','band']+LABELS+[k for k in ('aha','source_dx') if k in req[0]])
 write_csv(out/'excluded.csv',exc,['record_id','reason'])
 man={'set':name,'built_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source':source,'eligible':len(rows),'kept':len(keep),'excluded':len(exc),
  'patients':len({r['patient_id'] for r in req}),'by_band':{b:sum(r['band']==b for r in req) for _,_,b in __import__('common').BANDS},
  'sha256':{'requests.csv':sha(out/'requests.csv'),'real8.npy':sha(out/'real8.npy'),'prepare_sets.py':sha(__file__),'prepare.py':sha(D/'prepare.py')}}
 (out/'manifest.json').write_text(json.dumps(man,indent=1));print(json.dumps({k:man[k] for k in ('set','eligible','kept','excluded','patients','by_band')}))
def gen_val():
 rows=[r for r in read_csv(D/'data/real.csv') if r['split']=='gen_val'];allr=read_csv(D/'data/real.csv')
 idx={r['record_id']:i for i,r in enumerate(allr)};X=np.load(D/'data/real.npz')['x']
 out=SETS/'gen_val';out.mkdir(parents=True,exist_ok=True)
 req=[{**{k:r[k] for k in ['record_id','patient_id','age','male']+LABELS+['aha']},'request_id':f'gen_val_{j:05d}','band':band(float(r['age']))} for j,r in enumerate(rows)]
 np.save(out/'real8.npy',X[[idx[r['record_id']] for r in rows]].astype('float16'))
 write_csv(out/'requests.csv',req,['request_id','record_id','patient_id','age','male','band']+LABELS+['aha']);write_csv(out/'excluded.csv',[],['record_id','reason'])
 man={'set':'gen_val','built_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source':'diffusion/data/real.npz (gen_val split), no new signal reading','kept':len(req),
  'patients':len({r['patient_id'] for r in req}),'by_band':{b:sum(r['band']==b for r in req) for _,_,b in __import__('common').BANDS},
  'sha256':{'requests.csv':sha(out/'requests.csv'),'real8.npy':sha(out/'real8.npy')}}
 (out/'manifest.json').write_text(json.dumps(man,indent=1));print(json.dumps(man['by_band']),len(req))
if __name__=='__main__':
 what=sys.argv[1]
 if what=='gen_val':gen_val()
 elif what=='holdout':
  require_lock('holdout');build('holdout',zzu_rows('holdout'),load_zzu,'ZZU hold-out partition, same inclusion as prepare.py')
 elif what=='external':
  require_lock('external');build('external',external_rows(),load_ext,'ecg-arrhythmia 1.0.0 (PhysioNet, CC BY 4.0), ages 1-14, labels only SR/ST/SA/SB, requested as normal')
 elif what=='loader-test':
  n=int(sys.argv[2]) if len(sys.argv)>2 else 20;rows=external_rows(adults_only=True)[:n]
  with Pool(4) as p:res=p.map(load_ext,rows)
  ok=[x for x,_ in res if x is not None];print('adult external records loaded',len(ok),'of',len(rows),'shape',ok[0].shape if ok else None,'reasons',{w for _,w in res if w},
   'median lead II p2p mV',float(np.median([np.ptp(x[1].astype('float32')) for x in ok])) if ok else None)
 else:raise SystemExit(__doc__)
