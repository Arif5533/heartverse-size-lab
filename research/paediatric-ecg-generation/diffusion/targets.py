"""Arm B generation targets drawn from the Stage 1 profiles (never from the record being imitated).

Heart rate, PR, P, QRS, QT and the three axes are drawn jointly through the Stage 1 copula for the age band, then
converted with the profile quantile functions (toddler heart-rate override included). QT is moved along the age-band
QT-RR relation to the drawn heart rate. Sinus tachycardia/bradycardia requests get heart rate beyond the age
p98/p2, as in the simulator (x1.03-1.3 above p98, x0.75-0.97 below p2)."""
from pathlib import Path
import sys
import numpy as np
from scipy.stats import norm
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'vcg-simulator'))
from simulate import P,value,band
from model import TARGETS
from train import LABELS
KEYS=['heart_rate_bpm','pr_ms','p_ms','qrs_ms','qt_ms','qrs_axis_wrapped_deg','t_axis_deg','p_axis_deg']
def draw(age,male,labels,rng):
 C=np.array(P['copula_correlation'][band(age)]);keys=P['copula_correlation']['features'];ix=[keys.index(k) for k in KEYS]
 u=np.clip(norm.cdf(np.linalg.cholesky(C[np.ix_(ix,ix)])@rng.standard_normal(len(ix))),.005,.995)
 t={k:value(k,age,male,ui) for k,ui in zip(KEYS,u)};hr0=t['heart_rate_bpm']
 if 'override' in P['features']['heart_rate_bpm']:hr0=value('heart_rate_bpm',age,male,u[0],'zzu')  # HR at which this QT was observed
 if labels[LABELS.index('sinus_tachycardia')]:t['heart_rate_bpm']=value('heart_rate_bpm',age,male,.98)*rng.uniform(1.03,1.3)
 if labels[LABELS.index('sinus_bradycardia')]:t['heart_rate_bpm']=value('heart_rate_bpm',age,male,.02)*rng.uniform(.75,.97)
 t['qt_ms']*=(hr0/t['heart_rate_bpm'])**P['qt_rr'][band(age)]['exponent_b']
 t['qrs_axis_deg']=t.pop('qrs_axis_wrapped_deg');return {k:t[k] for k in TARGETS}
def draw_all(ages,males,labels,seed=0):
 rng=np.random.default_rng(seed);return [draw(float(a),float(m),l,rng) for a,m,l in zip(ages,males,labels)]
