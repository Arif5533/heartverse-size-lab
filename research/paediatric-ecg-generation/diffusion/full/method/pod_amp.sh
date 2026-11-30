#!/usr/bin/env bash
# Pod run 3 (development data only): train B* with amplitude targets (one seed), generate one sample per gen_val
# request with the population prior + beat-type guidance 1.0, measure. About 35 minutes on one RTX 4090.
set -uo pipefail; cd "$(dirname "$0")"; mkdir -p logs_amp; LOGD="$PWD/logs_amp"; S="$LOGD/status"
pip install -q --break-system-packages "numpy==2.0.2" "scipy==1.13.1" "pandas==2.3.3" "scikit-learn==1.6.1" wfdb "neurokit2==0.2.10" 2>&1 | tail -1
python -c "import torch;assert torch.cuda.is_available(),'no CUDA';print('cuda ok')" || { echo "FAILED no CUDA" >> $S; exit 1; }
run () { echo "== $1 $(date -u)" >> $S; shift; "$@" >> "$LOGD/run.log" 2>&1; rc=$?; echo "   exit $rc $(date -u)" >> $S; [ $rc = 0 ] || { echo "FAILED step (exit $rc)" >> $S; exit 1; }; }
while [ ! -e ../../data/sim.ready ]; do sleep 5; done
run trainBamp python -W ignore -u train_star.py --arm B --amps --steps 20000 --pretrain-steps 8000 --out runs_star/Bamp_s0 --seed 20261028
run genBamp python -W ignore gen_star.py --set gen_val --arm Bamp_pop --run runs_star/Bamp_s0 --j 0 --samples 0
cd ..
run measure python -W ignore measure_full.py out/gen_val/Bamp_pop/s0_k0.npy sets/gen_val/requests.csv out/gen_val/Bamp_pop/s0_k0.csv
echo "ALL DONE $(date -u)" >> "$S"
