#!/usr/bin/env bash
# Strong A vs B comparison (protocol_seeds.json), all runs on NVIDIA GPUs. Nov 17, 2026.
# Seeds: 20261028 (original), 1, 2. Runs per seed (B for seed 20261028 already exists):
#   A_s{seed}   arm A, 20,000 real steps
#   A28_s{seed} A_s{seed} continued to 28,000 steps (compute-matched control)
#   B_s{seed}   arm B, 8,000 simulator + 20,000 real steps
#   Bt_s{seed}  arm B targets only, 20,000 real steps, no simulator pretraining
#   As_s{seed}  arm A + 8,000 simulator steps (targets hidden) + 20,000 real steps
# A run is complete when runs/<run>/log.json exists. Usage: bash run_seeds.sh <number of GPUs: 1 or 2>
set -uo pipefail
cd "$(dirname "$0")"
NG="${1:-2}"
sha256sum -c SHA256SUMS || exit 1
mkdir -p runs logs

T () { CUDA_VISIBLE_DEVICES=$1 python -W ignore -u train.py "${@:3}" >> logs/$2.log 2>&1; echo "$2 exit $? $(date -u)" >> logs/status; }
a_job () {  # $1 seed $2 gpu
  T $2 A_s$1 --arm A --steps 20000 --seed $1 --out runs/A_s$1
  cp -r runs/A_s$1 runs/A28_s$1 && rm -f runs/A28_s$1/log.json
  T $2 A28_s$1 --arm A --steps 28000 --seed $1 --out runs/A28_s$1 --resume
}
b_job ()  { T $2 B_s$1  --arm B --steps 20000 --pretrain-steps 8000 --seed $1 --out runs/B_s$1; }
bt_job () { T $2 Bt_s$1 --arm B --steps 20000 --pretrain-steps 0    --seed $1 --out runs/Bt_s$1; }
as_job () { T $2 As_s$1 --arm A --steps 20000 --pretrain-steps 8000 --seed $1 --out runs/As_s$1; }

if [ "$NG" = "2" ]; then   # about 144k and 140k steps per GPU
  ( a_job 20261028 0; bt_job 20261028 0; a_job 1 0; bt_job 1 0; a_job 2 0; bt_job 2 0; echo "queue0 done $(date -u)" >> logs/status ) &
  ( as_job 20261028 1; b_job 1 1; as_job 1 1; b_job 2 1; as_job 2 1; echo "queue1 done $(date -u)" >> logs/status ) &
else
  ( a_job 20261028 0; bt_job 20261028 0; as_job 20261028 0; for s in 1 2; do a_job $s 0; b_job $s 0; bt_job $s 0; as_job $s 0; done; echo "queue0 done $(date -u)" >> logs/status ) &
fi
wait
echo "ALL DONE $(date -u)" >> logs/status
