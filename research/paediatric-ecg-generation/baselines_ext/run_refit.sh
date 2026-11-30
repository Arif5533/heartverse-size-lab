#!/usr/bin/env bash
# Amendment 4 refit: DiffuSETS and SE-Diff with ~20k updates (batch 256, 590 epochs); reuses the trained VAE, latents, mini decoder and prior.
cd "$(dirname "$0")"; S=20261028; export ZZU_FAIR=1
step () { echo "== $* $(date -u)" >> logs/status_fair; python -W ignore -u zzu_baselines.py "$@" >> logs/fair_$1_$2.log 2>&1; echo "   exit $? $(date -u)" >> logs/status_fair; }
step train diffusets --seed $S
step generate diffusets --seed $S
step train sediff --seed $S
step generate sediff --seed $S
echo "ALL DONE $(date -u)" >> logs/status_fair
