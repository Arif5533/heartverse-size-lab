# Paediatric ECG generation (research code)

This folder holds the code and the summary reports for a diffusion model that generates 12-lead ECGs for children aged 1–14. It is work in progress toward a paper.

**Status:** method development. The protocol (`diffusion/protocol_full_baselines.json`) is a **draft and not yet locked or registered**. Every result here is exploratory, measured on development data that has been looked at many times. None of it is a final result.

## What is not included

- No ECG data of any kind: no real ECGs, no generated ECGs, no request lists with patient or record IDs.
- No model weights or checkpoints.
- No third-party baseline source code: DiffuSETS, SSSD-ECG and SE-Diff come from their own repositories under their own licences. This folder holds only our wrapper scripts.
- No pod addresses or keys.

The code expects the datasets and outputs in local folders that are not part of this repo, so it will not run as is.

## Layout

- `diffusion/`: the first generator (arms A and B), training, sampling, evaluation and earlier comparison reports (`results/`).
- `diffusion/full/`: the full evaluation framework. It covers:
  - request sets and targets;
  - measurements, Fréchet distance and PRDC;
  - the waveform real-vs-fake test and statistics;
  - a lock check that blocks the hold-out until the protocol is registered.
- `diffusion/full/method/`: the current method:
  - the rhythm skeleton and artifact handling (`skeleton.py`);
  - the improved network (`train_star.py`) and sampling with beat-type guidance (`sample_star.py`);
  - the population prior (`popprior.py`);
  - calibration and diagnostic scripts.
  
  Results are in `pod1/`, `pod3/frozen_dev_results.md` and `pod3/rev2_dev_results.md`.
- `baselines_ext/`: wrappers for running the baseline models on the same requests.

## Current development results (exploratory)

These are means over 3 samples per request, on development data, with one training seed and the backup encoder. Details are in `diffusion/full/method/pod3/rev2_dev_results.md`.

| Model | Distance to real (real vs real ≈ 3.7) | Real-vs-fake AUROC (0.5 = indistinguishable) |
|---|---|---|
| Current model (B\*, amplitude targets, population prior revision 2) | 3.7 | 0.73 |
| DiffuSETS trained on the same children | 6.0 | 0.98 |
| Same improvements without developmental knowledge (A\*) | 6.8 | 0.82 |
| Original B | 11.6 | 0.88 |
