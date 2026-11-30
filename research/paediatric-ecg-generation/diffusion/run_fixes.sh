#!/usr/bin/env bash
# Pod: tuning sweep C0-C6 on the tune half (B seed 20261028), automatic selection by protocol_fixes.json rule,
# then the chosen configuration for all gen_val requests and 3 B seeds (saved for evaluate.py on the Mac).
cd "$(dirname "$0")"; mkdir -p logs results/fixes
pip install -q --break-system-packages "numpy==2.0.2" "scipy==1.13.1" "pandas==2.3.3" "scikit-learn==1.6.1" wfdb "neurokit2==0.2.10" 2>&1 | grep -iv warn | tail -1
python -c "import neurokit2;print('neurokit2',neurokit2.__version__)" >> logs/status
run () { echo "== $1 $(date -u)" >> logs/status; python -W ignore -u tune_eval.py --run runs/B --subset tune "${@:2}" > logs/$1.log 2>&1; echo "   exit $? $(date -u)" >> logs/status; }
run C0 --name C0 --mode default
run C1 --name C1 --mode siminit --t_start 0.9
run C2 --name C2 --mode siminit --t_start 0.8
run C3 --name C3 --mode siminit --t_start 0.7
run C4 --name C4 --mode siminit --t_start 0.6
run C5 --name C5 --mode default --guidance 2.5
run C6 --name C6 --mode default --steps 100
python - <<'PY' >> logs/status 2>&1
import json,glob,numpy as np
M={'age_centile_bias':-1,'real_vs_generated_auroc':-1,'age_mae_years':-1,'rate_rhythm_adherence':1,'false_early_beats_normal':-1}
R={json.load(open(f))['name']:json.load(open(f)) for f in glob.glob('results/fixes/C*_B.json')}
names=sorted(R);rank={n:[] for n in names}
for m,s in M.items():
  vals=sorted(names,key=lambda n:-s*R[n][m])
  for i,n in enumerate(vals):rank[n].append(i+1)
mr={n:float(np.mean(rank[n])) for n in names};best=sorted(names,key=lambda n:(mr[n],R[n]['false_early_beats_normal']))[0]
chosen=best if mr[best]<mr.get('C0',99) else 'C0'
json.dump({'mean_rank':mr,'ranks':rank,'chosen':chosen,'config':R[chosen]},open('results/fixes/selection.json','w'),indent=1)
print('SELECTED',chosen,'mean ranks',mr)
PY
CH=$(python -c "import json;print(json.load(open('results/fixes/selection.json'))['chosen'])")
if [ "$CH" != "C0" ]; then
  ARGS=$(python -c "import json;c=json.load(open('results/fixes/selection.json'))['config'];print(f\"--mode {c['mode']} --t_start {c['t_start']} --guidance {c['guidance']} --steps {c['steps']}\")")
  for r in B B_s1 B_s2; do echo "== final $r $(date -u)" >> logs/status; python -W ignore -u tune_eval.py --run runs/$r --name FINAL_$CH --subset all $ARGS --save results/fixes/FINAL_${r}.npy > logs/final_$r.log 2>&1; echo "   exit $? $(date -u)" >> logs/status; done
fi
echo "ALL DONE $(date -u)" >> logs/status
