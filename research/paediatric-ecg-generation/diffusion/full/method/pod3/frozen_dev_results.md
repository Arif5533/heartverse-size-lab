# Frozen current-best model: development results (exploratory)

Run finished Nov 30, 2026, 06:16 EST. Raw numbers: `frozen_dev_results.json`.

**Model:** B* with rhythm skeleton, artifact handling and amplitude targets (`pod3/runs_star/Bamp_s0`, one training seed), plus the population prior, classifier-free guidance 1.5 and beat-type guidance 1.0.

**Data:** 1,004 gen_val ECGs, 3 generated samples per request, backup encoder (ptbxl_cnn, 100 Hz). Primary reference: artifact-free real ECGs.

**Caveat:** gen_val has been reused for many design choices, so this is exploratory, not the registered test.

| Measure | Mean of 3 samples | Spread across samples (SD) | Reference |
|---|---|---|---|
| Distance to clean real ECGs (lower is better) | **3.67** | 0.12 | Real vs real: about 3.7 (3.2–4.4) |
| By age band, 1–2 / 3–5 / 6–9 / 10–14 | 8.3 / 2.9 / 2.2 / 1.2 | – | Real floor: 8.1 / 3.1 / 2.0 / 1.0 |
| Distance to all real ECGs | 3.65 | 0.06 | – |
| Variety (recall), clean | 0.88 | 0.001 | – |
| Realism (precision), clean | 0.90 | 0.007 | – |
| Waveform real-vs-fake AUROC, clean (lower is better; 0.5 = indistinguishable) | **0.746** | 0.013 | Original B 0.884; DiffuSETS 0.98 |
| False early beats in normal ECGs | 8.9% | 1.1 | Clean real: 5.7% |
| PVC requests with a confirmed PVC | 68% | 8.5 | Real marked PVC beats: 64% |
| PAC requests with a confirmed PAC | 95% | 2.1 | – |
| Amplitude spread vs clean real (1.0 = real) | 1.15 | 0.03 | 1.0 |
| ECGs with a lead above 5 mV | 0.7% | 0.1 | – |
| Positive T in V1, 1–2 / 3–5 / 6–9 / 10–14 | 14 / 10 / 19 / 40% | – | Clean real: 21 / 13 / 13 / 26% |

## Comparison on development data

| Model | Distance to real | Waveform AUROC |
|---|---|---|
| **Frozen B\*** | **3.7** | **0.75** |
| DiffuSETS, from scratch on our children | 6.0 | 0.98 |
| A\* (no targets) | 6.8 | 0.82 |
| DiffuSETS, adult model fine-tuned (handicapped) | 7.9 | 0.985 |
| A28 (original) | 10.8 | 0.88 |
| B (original) | 11.6 | 0.88 |

## Remaining gaps

- False early beats in normal ECGs: 8.9% against 5.7%.
- Amplitude spread: 1.15.
- Positive T in V1 at ages 10–14: too frequent.
- One training seed only.
- ECG-FM (the main encoder) not yet run.
- LEAD-DM and SSSD-ECG not yet tested.
- The hold-out test has not been run.
