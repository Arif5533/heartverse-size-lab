#!/usr/bin/env bash
# Train Heartverse diffusion arm B on a RunPod NVIDIA GPU.
# Usage (inside the unpacked folder):  bash run_B.sh          # fresh start
#                                      bash run_B.sh --resume # continue after an interruption
# Same settings as the planned Mac run: 8,000 simulator steps, then 20,000 real-data steps.
set -euo pipefail
cd "$(dirname "$0")"

echo "== GPU"; nvidia-smi --query-gpu=name,memory.total --format=csv
python - <<'PY'
import sys, torch, numpy
print("torch", torch.__version__, "| numpy", numpy.__version__, "| cuda", torch.cuda.is_available())
sys.exit(0 if torch.cuda.is_available() else "ERROR: CUDA is not available. Use a GPU pod with a PyTorch template.")
PY

echo "== Checking files"; sha256sum -c SHA256SUMS

RESUME="${1:-}"
if [ "$RESUME" != "--resume" ] && [ -e runs/B/last.pt ]; then
  echo "runs/B/last.pt already exists. Run 'bash run_B.sh --resume' to continue, or remove runs/B to start over."; exit 1
fi
mkdir -p runs
echo "# start $(date -u) $RESUME" >> runs_B.log
nohup python -W ignore -u train.py --arm B --steps 20000 --pretrain-steps 8000 --out runs/B $RESUME >> runs_B.log 2>&1 &
echo "== Training started (PID $!). Watch it with:  tail -f runs_B.log"
echo "When the log stops and runs/B/log.json exists, pack the results with:"
echo "  tar czf B_results.tar.gz runs/B runs_B.log"
