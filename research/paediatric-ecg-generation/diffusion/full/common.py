"""Shared paths, constants, lock guard and the real-reference round trip for the full baseline study
(../protocol_full_baselines.json). Run everything with /usr/bin/python3 (3.9; neurokit2 0.2.10).

Round trip (protocol 'real_reference_pipeline'): every real reference ECG takes exactly the path of B's output,
  8 independent leads at 256 Hz -> float16 -> limb leads derived (Einthoven/Goldberger) -> 500 Hz -> float16,
so a real-vs-generated classifier cannot tell the two apart by the pipeline alone.
"""
from pathlib import Path
import csv,json,sys
import numpy as np
from scipy.signal import resample_poly
HERE=Path(__file__).resolve().parent;D=HERE.parent;EXP=D.parent;S1=EXP/'age-profiles'
for p in (str(S1),str(D)):
 if p not in sys.path:sys.path.insert(0,p)
from model import limb_from_8
PROTOCOL=D/'protocol_full_baselines.json';SETS=HERE/'sets';OUT=HERE/'out'
LABELS=['normal','sinus_tachycardia','sinus_bradycardia','sinus_arrhythmia','pac','pvc','other_findings']
BANDS=[(1,3,'1-2'),(3,6,'3-5'),(6,10,'6-9'),(10,15,'10-14')]
FEATS=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms','qtc_bazett_ms','qrs_axis_wrapped_deg','p_axis_deg','t_axis_deg','r_v1_mv','s_v1_mv','r_v5_mv','r_v6_mv','s_v6_mv','t_v1_mv','t_v5_mv','rs_ratio_v1','rmssd_ms']
SITE_INVARIANT=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms','qtc_bazett_ms','qrs_axis_wrapped_deg','p_axis_deg','t_axis_deg']  # external set: intervals, axes (+ limb amplitudes once measured)
SAMPLE_SEEDS=[20261128,20261129,20261130]   # generation noise seeds, one per generated sample (protocol 'uncertainty')
TARGET_SEEDS=[20261029,20261030,20261031]   # Stage 1 profile target draws, one per sample
DONOR_SEEDS=[20261131,20261132,20261133]    # B_donor target draws, one per sample
LOCKED_SETS={'holdout','external'}
def band(age):
 for lo,hi,name in BANDS:
  if lo<=age<hi:return name
 raise ValueError(f'age {age} outside 1-14 y')
def num(v):
 try:return float(v)
 except (TypeError,ValueError):return float('nan')
def protocol():return json.loads(PROTOCOL.read_text())
def require_lock(set_name):
 """Hold-out and external signals may be read only after the protocol is locked AND publicly registered."""
 if set_name not in LOCKED_SETS:return
 p=protocol();reg=p.get('preregistration_and_blinding',{}).get('registration_id')
 if not p.get('locked_utc') or not reg:
  raise SystemExit(f"Refusing to read '{set_name}': protocol_full_baselines.json is not locked and publicly registered "
                   "(locked_utc and preregistration_and_blinding.registration_id must both be set).")
def roundtrip(x8):
 """(n, 8, 2560) mV at 256 Hz -> (n, 12, 5000) mV at 500 Hz, the same steps as sample.Generator.generate."""
 x8=np.asarray(x8).astype('float16').astype('float32');x12=limb_from_8(x8)
 return resample_poly(x12,125,64,axis=-1)[...,:5000].astype('float16').astype('float32')
def read_csv(p):
 with open(p) as f:return list(csv.DictReader(f))
def write_csv(p,rows,fields=None):
 Path(p).parent.mkdir(parents=True,exist_ok=True);fields=fields or list(dict.fromkeys(k for r in rows for k in r))
 with open(p,'w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def label_matrix(rows):return np.array([[float(r[l]) for l in LABELS] for r in rows],'float32')
