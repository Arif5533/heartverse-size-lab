# Step 3: diffusion generators A and B

Two diffusion models generate 10 s, 12-lead pediatric ECGs (ages 1–14) for a requested age, sex and rhythm. The question: does adding developmental knowledge (B) produce more age-appropriate ECGs than age conditioning alone (A)? Completed November 17, 2026.

## Arms

| | A | B |
|---|---|---|
| Network | U-Net, 14.1 M parameters (`model.py`) | same |
| Data | ZZU development patients only: `gen_train` 8,532 records from 7,177 patients; `gen_val` 1,004 records from 828 patients. Held-out patients are never read. | same |
| Conditioning | age, sex, rhythm labels | same, plus 8 timing/axis targets (Stage 1 measurements during training; drawn from the Stage 1 profiles at generation) |
| Training | 20,000 real-data steps | 8,000 steps on 16,000 simulator ECGs, then the same 20,000 real-data steps |
| Settings | batch 32, learning rate 2e-4, EMA 0.999, label dropout 0.15, PAC/PVC sampled 3× | same |
| Hardware | Mac M4 GPU (MPS) | RunPod RTX 4090 (CUDA) |
| Final EMA validation loss | 0.0935 | 0.0956 (not comparable: B's loss includes the measured targets) |

B received extra compute: the 8,000 simulator steps. The hardware also differed, so the arithmetic is not bit-identical. Both models were evaluated on the Mac with the same script.

## Evaluation (`evaluate.py`, identical for A and B)

For each of the 1,004 `gen_val` records, one ECG is generated with the same age, sex and rhythm labels (guidance 1.5, 50 sampling steps, seed 20261028). Every generated and real ECG is measured with the Stage 1 pipeline (`../age-profiles/features.py`). Results: `runs/A/eval/metrics.json`, `runs/B/eval/metrics.json`.

### 1. Normal requests stay inside the normal range for their age (n = 154)

Values show the share inside the age p2–p98 range and the median centile. Ideal: about 0.96 inside, with a median centile of 0.50.

| Feature | A inside / median | B inside / median | Real inside / median |
|---|---|---|---|
| Heart rate | 0.94 / 0.49 | 0.96 / 0.46 | 0.97 / 0.51 |
| QT | 0.95 / 0.62 | 0.95 / 0.56 | 0.96 / 0.50 |
| QTc (Bazett) | 0.92 / 0.63 | 0.97 / 0.53 | 0.97 / 0.53 |
| QRS axis | 0.99 / 0.41 | 0.99 / 0.49 | 0.92 / 0.48 |
| R V1 | 0.97 / 0.29 | 1.00 / 0.35 | 0.97 / 0.52 |
| R V5 | 0.95 / 0.28 | 0.97 / 0.42 | 0.96 / 0.53 |
| R V6 | 0.97 / 0.30 | 0.98 / 0.45 | 0.94 / 0.50 |
| T V5 | 0.93 / 0.30 | 0.97 / 0.40 | 0.94 / 0.50 |
| RMSSD (beat-to-beat variability) | 0.79 / 0.95 | 0.85 / 0.89 | 0.93 / 0.53 |

The other features (PR, P, QRS, P/T axis, S V1, S V6, T V1, RS V1) were 0.95–1.00 inside for both models. Full table: `metrics.json`.

- Both models keep normal ECGs inside the age ranges.
- B's medians sit closer to 0.5, mainly for chest-lead amplitudes and QT/QTc. A's chest-lead R waves are too small (median centile about 0.3).
- **Both models produce too much beat-to-beat variability**, with RMSSD near the top of the normal range.

### 2. Realism and age

| Check | A | B | Reference |
|---|---|---|---|
| Real-vs-generated classifier AUROC (0.5 = indistinguishable) | 0.956 | 0.937 | — |
| Age recovered from generated ECGs, MAE (years) | 2.06 | 1.85 | real `gen_val`: 2.04 |

- Generated ECGs are still easy to tell apart from real ones by their measured features, for both models.
- B's ECGs carry age information at least as well as real ECGs do.

### 3. Rhythm

| Request | Check | Real | A | B |
|---|---|---|---|---|
| Sinus tachycardia (n = 170) | heart rate above age p98 | 0.81 | 0.69 | **0.92** |
| Sinus bradycardia (n = 83) | heart rate below age p2 | 0.84 | 0.69 | **0.92** |
| Normal (n = 154) | flagged with an early narrow beat ("A-like") | 0.08 | **0.58** | **0.42** |
| PAC (n = 39) | A-like early beat found | 0.49 | 0.72 | 0.74 |
| PVC (n = 50) | wide early beat found ("V-like") | 0.30 | 0.20 | 0.14 |

- B follows rate rhythms better than A.
- **Ectopic beats are not under control in either model.**
  - Generated *normal* ECGs are often flagged with early beats: 58% for A and 42% for B, versus 8% for real ECGs. This matches the excess RMSSD: generated rhythms are irregular.
  - So the PAC result (72–74%) is mostly irregular timing, not real PACs.
  - Generated PVC requests rarely contain a wide early beat (20% for A, 14% for B).
  - Neither model should be used to create PAC or PVC training examples yet.

### 4. Memorisation (feature space)

| | A | B | Real `gen_val` |
|---|---|---|---|
| Median distance to nearest training ECG (standardised features) | 1.42 | 1.34 | 1.61 |
| Share closer than the real 5th percentile | 0.07 | 0.11 | 0.05 by definition |

Generated ECGs sit somewhat closer to training ECGs than real held-out ECGs do, and B more so than A. This uses measured features only. It is a warning sign worth checking at the waveform level, not proof of copying.

## Summary

B, which adds the profiles and the simulator, beats A on age-appropriate amplitudes and QT/QTc, age recovery, and tachycardia/bradycardia. Neither model is realistic enough to be indistinguishable (AUROC about 0.94–0.96). Neither model controls rhythm regularity or ectopic beats. These results come from one training run per arm and one generated sample per condition, with no confidence intervals. Differences of a few percentage points between A and B should not be over-read.

## Limitations

- One seed per arm. B had extra compute and different hardware.
- No intervals: per-record results were not saved by `evaluate.py`.
- Ectopy detection is an automatic scan, not a clinician read.
- PAC/PVC groups are small (39 and 50).
- Fidelity to measured features is not proof of usefulness for a classifier. That needs the planned real-patient classifier experiment.

## Reproduce

```bash
/usr/bin/python3 prepare.py && /usr/bin/python3 prepare.py features && /usr/bin/python3 prepare_sim.py
/usr/bin/python3 train.py --arm A --steps 20000 --out runs/A
/usr/bin/python3 train.py --arm B --steps 20000 --pretrain-steps 8000 --out runs/B   # was run on RunPod: runpod_B/README_RUNPOD.md
/usr/bin/python3 evaluate.py runs/A && /usr/bin/python3 evaluate.py runs/B
```

Logs: `runs_A.log`, `runs_B_runpod.log`, `eval_A.log`, `eval_B.log`. `runs/A2000` is an early 2,000-step check, not a result.
