"""Gate 2 baselines (free, no training): generate ECGs for the 1,004 gen_val requests with
  base_vcg    - our Stage 2 VCG simulator alone (age model + rhythm rules; no diffusion)
  base_ecgsyn - ECGSYN 12-lead (neurokit2 'multileads'), heart rate drawn from the Stage 1 age profiles
Rhythm per request, by priority: pvc > pac > sinus_tachycardia > sinus_bradycardia > sinus.
ECGSYN cannot make ectopic beats, so PAC/PVC requests get sinus rhythm at the drawn heart rate.
Output: runs/<name>/generated_external.npy (1004 x 12 x 5000, mV, 500 Hz) + external.json; then
  python3 evaluate_external.py runs/<name>

  python3 baselines/gen_simulators.py vcg|ecgsyn
"""
from pathlib import Path
import csv,json,sys,warnings
import numpy as np
from multiprocessing import Pool
warnings.filterwarnings('ignore')
ROOT=Path(__file__).resolve().parent.parent;sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parent/'vcg-simulator'))
LABELS=['normal','sinus_tachycardia','sinus_bradycardia','sinus_arrhythmia','pac','pvc','other_findings']
def rhythm(r):
 for k in ('pvc','pac','sinus_tachycardia','sinus_bradycardia'):
  if r[k]=='1':return k
 return 'sinus'
def vcg(item):
 i,r=item;from simulate import simulate
 x,_=simulate(age=float(r['age']),male=int(float(r['male'])),rhythm=rhythm(r),seed=20261118+i);return x.astype('float32')
def ecgsyn(item):
 i,r,hr=item;import neurokit2 as nk
 df=nk.ecg_simulate(duration=10,sampling_rate=500,heart_rate=float(hr),method='multileads',random_state=20261118+i)
 return df[['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6']].values.T.astype('float32')[:, :5000]
def main():
 name=sys.argv[1];val=[r for r in csv.DictReader((ROOT/'data/real.csv').open()) if r['split']=='gen_val']
 out=ROOT/'runs'/f'base_{name}';out.mkdir(parents=True,exist_ok=True)
 if name=='vcg':
  with Pool(6) as p:X=p.map(vcg,list(enumerate(val)),chunksize=8)
  notes='Stage 2 VCG simulator, rhythm by label priority, seed 20261118+i. sinus_arrhythmia/other_findings -> sinus.'
 elif name=='ecgsyn':
  from targets import draw_all
  lab=np.array([[float(r[l]) for l in LABELS] for r in val]);t=draw_all([float(r['age']) for r in val],[float(r['male']) for r in val],lab,seed=20261118)
  with Pool(6) as p:X=p.map(ecgsyn,[(i,r,t[i]['heart_rate_bpm']) for i,r in enumerate(val)],chunksize=8)
  notes='neurokit2 ecg_simulate multileads (ECGSYN-based), heart rate drawn from Stage 1 profiles (targets.draw_all, seed 20261118); no ectopy; generic morphology.'
 X=np.stack(X);assert X.shape==(len(val),12,5000) and np.isfinite(X).all()
 np.save(out/'generated_external.npy',X.astype('float32'))
 (out/'external.json').write_text(json.dumps({'name':f'base_{name}','record_ids':[r['record_id'] for r in val],'notes':notes},indent=1))
 print(name,X.shape,'median ptp lead II',float(np.median(np.ptp(X[:,1],axis=-1))))
if __name__=='__main__':main()
