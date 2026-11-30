#!/usr/bin/env bash
# Pod run 1 (development data only): train A* and B* (one seed), then generate ONE sample per request for every arm
# of the internal test on gen_val and measure it (trimmed to fit a $4.90 balance). Expected about 2 GPU-hours.
#   bash pod_star.sh            (from experiments/diffusion/full/method on the pod; logs in logs_star/)
# Needs: ../../data (real.*, sim.*, protocol.json), ../../runs/{B,B_s1,B_s2,A28_*}/ema.pt, ../sets/gen_val,
#        skeleton_real.npz, skeleton_sim.npz, ../../../age-profiles, ../../../vcg-simulator.
set -uo pipefail; cd "$(dirname "$0")"; mkdir -p logs_star; LOGD="$PWD/logs_star"; S="$LOGD/status"
pip install -q --break-system-packages "numpy==2.0.2" "scipy==1.13.1" "pandas==2.3.3" "scikit-learn==1.6.1" wfdb "neurokit2==0.2.10" 2>&1 | tail -1
python -c "import torch;assert torch.cuda.is_available(),'no CUDA';print('cuda ok')" || exit 1
run () { echo "== $1 $(date -u)" >> $S; shift; "$@" >> "$LOGD/run.log" 2>&1; echo "   exit $? $(date -u)" >> $S; }
SEED=20261028
run trainA python -W ignore -u train_star.py --arm A --steps 28000 --out runs_star/A_s0 --seed $SEED
while [ ! -e ../../data/sim.ready ]; do sleep 15; done   # simulator data is uploaded while A* trains
run trainB python -W ignore -u train_star.py --arm B --steps 20000 --pretrain-steps 8000 --out runs_star/B_s0 --seed $SEED
# improved arms
run genBstar  python -W ignore gen_star.py --set gen_val --arm Bstar       --run runs_star/B_s0 --j 0 --samples 0
run genAstar  python -W ignore gen_star.py --set gen_val --arm Astar       --run runs_star/A_s0 --j 0 --samples 0
run genBdonor python -W ignore gen_star.py --set gen_val --arm Bstar_donor --run runs_star/B_s0 --j 0 --samples 0
# original arms (Stage 1 internal test), seed 0 of each
cd ..
run genB    python -W ignore generate_full.py --set gen_val --arm B       --run runs/B --j 0 --samples 0
run genA28  python -W ignore generate_full.py --set gen_val --arm A28     --run runs/A28_s20261028 --j 0 --samples 0
run genBd   python -W ignore generate_full.py --set gen_val --arm B_donor --run runs/B --j 0 --samples 0
run genBfix python -W ignore generate_full.py --set gen_val --arm Bfix    --run runs/B --j 0 --samples 0
run genVCG  python -W ignore generate_full.py --set gen_val --arm VCG     --run - --j 0 --samples 0
for f in out/gen_val/*/s*_k*.npy; do c="${f%.npy}.csv"; [ -e "$c" ] || run "measure $f" python -W ignore measure_full.py "$f" sets/gen_val/requests.csv "$c"; done
echo "ALL DONE $(date -u)" >> "$S"
