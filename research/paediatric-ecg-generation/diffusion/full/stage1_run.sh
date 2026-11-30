#!/usr/bin/env bash
# Stage 1 internal test (protocol 'stages.stage1_internal_test'), development data only, Mac.
# Generates B, A28, B_donor, Bfix (3 training seeds x 3 samples) and the VCG simulator (3 samples) for all gen_val
# requests, then measures every output. Skips files that already exist, so it can be re-run after an interruption.
#   bash stage1_run.sh   (log: out/gen_val/stage1_run.log)
cd "$(dirname "$0")"; PY=/usr/bin/python3; LOG=out/gen_val/stage1_run.log; mkdir -p out/gen_val
B_RUNS=(runs/B runs/B_s1 runs/B_s2); A_RUNS=(runs/A28_s20261028 runs/A28_s1 runs/A28_s2)
gen () { $PY -W ignore generate_full.py --set gen_val --arm "$1" --run "$2" --j "$3" --samples 0,1,2 >> $LOG 2>&1 || echo "FAILED gen $*" >> $LOG; }
echo "== start $(date)" >> $LOG
for j in 0 1 2; do gen B "${B_RUNS[$j]}" $j; gen A28 "${A_RUNS[$j]}" $j; gen B_donor "${B_RUNS[$j]}" $j; done
gen VCG - 0
for j in 0 1 2; do gen Bfix "${B_RUNS[$j]}" $j; done
echo "== generation done $(date)" >> $LOG
for f in out/gen_val/*/s*_k*.npy; do
  c="${f%.npy}.csv"; [ -e "$c" ] && continue
  $PY -W ignore measure_full.py "$f" sets/gen_val/requests.csv "$c" >> $LOG 2>&1 || echo "FAILED measure $f" >> $LOG
done
echo "== ALL DONE $(date)" >> $LOG
