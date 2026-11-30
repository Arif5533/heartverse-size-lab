"""Write protocol_seeds.json: the pre-specified A vs B comparison, locked before any new run is trained.
Records the design, the five primary measures, the decision rule and SHA-256 hashes of every script involved.
Refuses to overwrite an existing protocol. Run once: /usr/bin/python3 lock_protocol.py"""
from pathlib import Path
import hashlib,json,datetime
ROOT=Path(__file__).resolve().parent;P=ROOT/'protocol_seeds.json'
assert not P.exists(),'protocol already locked; amendments go in protocol_seeds_amendments.md'
sha=lambda p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
protocol={
 'locked_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'status':'Locked before training any run below. Existing results known at lock time: A (Mac, MPS, seed 20261028) and B (RunPod, CUDA, seed 20261028), see README.md.',
 'question':'Does developmental knowledge (Stage 1 profile targets + VCG simulator pretraining) make diffusion-generated pediatric ECGs more age-appropriate than age conditioning alone, at equal training compute, across seeds? Which component contributes?',
 'arms':{
  'A20':'arm A, 20,000 real-data steps',
  'A28':'A20 continued to 28,000 real-data steps (compute-matched control for B)',
  'B':'arm B: 8,000 simulator steps + 20,000 real-data steps, profile targets',
  'Bt':'arm B profile targets only: 20,000 real-data steps, no simulator pretraining',
  'As':'arm A + 8,000 simulator steps (targets hidden) + 20,000 real-data steps'},
 'seeds':[20261028,1,2],
 'hardware':'All arms on RunPod NVIDIA RTX 4090 (CUDA). B seed 20261028 is the existing run/B (also RTX 4090). The Mac-trained A is a sensitivity check only.',
 'fixed_settings':'Same network, data split, batch 32, lr 2e-4, EMA 0.999, label dropout 0.15, PAC/PVC 3x sampling (train.py). Evaluation: evaluate.py on all 1,004 gen_val records, guidance 1.5, 50 sampling steps, generation seed 20261028.',
 'primary_measures':{
  'age_centile_bias':'Normal requests: mean over 18 Stage 1 features of |median centile of generated ECGs - 0.5|. Lower is better.',
  'real_vs_generated_auroc':'Out-of-fold AUROC of a classifier separating real from generated ECGs on measured features + age (evaluate.py). Lower is better (0.5 = indistinguishable).',
  'age_mae_years':'Mean absolute error of age predicted from generated ECG features by a regressor trained on real gen_train ECGs. Lower is better.',
  'rate_rhythm_adherence':'Mean of: tachycardia requests with heart rate above age p98, bradycardia requests below age p2. Higher is better.',
  'false_early_beats_normal':'Normal requests (with a successful ectopy scan) containing at least one A-like or V-like premature beat (prematurity < 0.85 of median RR; evaluate.py ectopy scan). Lower is better.'},
 'uncertainty':'Patient-level bootstrap of gen_val (2,000 resamples, seed 20261117). In each resample the measure is computed per seed and averaged over the 3 seeds; differences are paired on the same resampled patients.',
 'primary_comparison':'B vs A28',
 'secondary_comparisons':['B vs A20','Bt vs A20 (targets alone)','As vs A28 (simulator alone)','B vs Bt','B vs As'],
 'decision_rule':'Per measure, an arm is "better" if the 95% CI of the difference excludes 0 in its favour AND it is better in every seed; "worse" if the CI excludes 0 against it. Overall "better" if better on at least 3 of 5 measures and worse on none; "mixed" if better on some; otherwise "not better". No multiplicity adjustment; all comparisons reported.',
 'secondary_checks':['Nearest-training-neighbour distance (memorisation screen)','Waveform-level copying check of the generated ECGs closest to training data, compared with real gen_val ECGs'],
 'not_claimed':'Generator fidelity is not evidence of classifier benefit. No clinician review of generated ECGs.',
 'sha256':{p:sha(p) for p in ['train.py','model.py','sample.py','targets.py','evaluate.py','compare.py','runpod_B/run_seeds.sh','data/protocol.json','data/real.csv','data/sim.csv']}}
P.write_text(json.dumps(protocol,indent=1));print('LOCKED',P,protocol['locked_utc'])
