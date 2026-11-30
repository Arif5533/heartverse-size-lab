#!/usr/bin/env bash
# Gate 3 pilot on one GPU: DiffuSETS and SE-Diff adapted to ZZU, one seed each (protocol_baselines.json).
# Run from the unpacked folder on the pod:  bash run_pilots.sh
set -uo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS || exit 1
pip install -q --break-system-packages numpy scipy pandas diffusers neurokit2 2>&1 | grep -iv warning | tail -1
S=20261028; mkdir -p logs
step () { echo "== $* $(date -u)" >> logs/status; python -W ignore -u zzu_baselines.py "$@" >> logs/$1${2:+_$2}.log 2>&1; echo "   exit $? $(date -u)" >> logs/status; }
step vae
step sediff_prereq
step train diffusets --seed $S
step generate diffusets --seed $S
step train sediff --seed $S
step generate sediff --seed $S
tar czf pilot_results.tar.gz logs zzu/vae.pth zzu/mini_decoder.pth zzu/simulator_prior.pkl zzu/diffusets_s$S zzu/sediff_s$S
sha256sum pilot_results.tar.gz > pilot_results.sha256
echo "ALL DONE $(date -u)" >> logs/status
