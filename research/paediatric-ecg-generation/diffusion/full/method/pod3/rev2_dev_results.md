# Prior revision 2: fixes for the remaining weaknesses (exploratory)

Nov 30, 2026. Same frozen network (`pod3/runs_star/Bamp_s0`, one training seed). Guidance 1.5 and beat-type guidance 1.0 are unchanged.
Only the population prior (`popprior.py`) changed, and every new setting was fitted on **gen_train children only**.
Raw numbers are in `rev2_dev_results.json`, `../amp_calib.json` and `../amp_calib_check.json`.

## Where each gap came from (`diag_remaining.py`)

- **False early beats.** The cause is the rhythm prior, not the network. The network follows the beat timing it is given:
  - when the timing is regular, it produces an early beat in 0.7% of ECGs;
  - when the timing has a short interval, it produces one in 92%.
  
  The prior put a short interval in 8–10% of normal ECGs. The excess was worst in young children: 17% at ages 1–2, against 4% in real children. One breathing rate (12–24 breaths/min) was used for all ages.
- **Amplitude spread.** Two sources: the prior's drawn targets were a little too spread in some age bands, and the network adds its own scatter.
- **Positive T in V1 at ages 10–14.** The prior asked for 34% positive and the network's scatter added more.
  - Real gen_train children have 31% positive, so part of the development-set gap (26%) is sampling noise.

## Fixes (fitted on gen_train only)

1. **Breathing rate by age.** Median breaths per minute fall with age, using approximate values from the paediatric centile charts (Fleming et al., *Lancet* 2011;377:1011–18; the exact values still need checking against the paper). The variation limits (1.6 normal / 3.0 sinus arrhythmia) were picked by a small sweep on clean gen_train beat timing (`calib_rhythm2.py`).
   - Weighted mismatch in the share of ECGs with a short interval: 0.044 → 0.030.
2. **Amplitude calibration.** The frozen network generated 800 gen_train requests (200 per age band) to estimate its scatter and bias for each amplitude and age band (`amp_calib.py`). The drawn amplitude target is then:
   - shrunk toward the local median, so that target spread plus network scatter matches the real spread;
   - offset to remove the network's bias.

## Results: development data, 3 samples per request (mean, with SD across samples)

| Measure | Frozen model | Revision 2 | Real reference |
|---|---|---|---|
| False early beats in normal ECGs | 8.9% (1.1) | **4.3%** (1.7) | 5.7% |
| Waveform real-vs-fake AUROC, clean (lower is better) | 0.746 (0.013) | **0.729** (0.009) | 0.5 = indistinguishable |
| PVC requests with a confirmed PVC | 68% (8.5) | **73%** (3.4) | real marked PVCs: 64% |
| PAC requests with a confirmed PAC | 95% (2.1) | 94% (3.2) | – |
| Distance to clean real ECGs | 3.67 (0.12) | 3.72 (0.16) | real vs real: about 3.7 (3.2–4.4) |
| By age band, 1–2 / 3–5 / 6–9 / 10–14 | 8.3 / 2.9 / 2.2 / 1.2 | 7.6 / 3.4 / 2.3 / 1.5 | 8.1 / 3.1 / 2.0 / 1.0 |
| Distance to all real ECGs (including artifacts) | 3.65 (0.06) | 4.04 (0.27) | – |
| Variety (recall), clean | 0.88 | 0.87 | – |
| Amplitude spread vs clean real | 1.15 | 1.13 | real vs real: 0.95–1.05 |
| Positive T in V1, 10–14 | 40% | 38% | 26% development set / 31% gen_train |

**Check on training requests (in-sample) for the amplitude calibration:** the spread went from 1.08 to 1.07. The amplitude calibration helps very little, even on the data it was fitted on. The remaining excess comes from the network's own scatter, which a prior-side correction cannot remove.

## Verdict

- **Fixed:** false early beats. The number is now at the real level; this was the main remaining defect.
- **Small improvements:** waveform AUROC and PVC.
- **Unchanged within noise:** distance to clean real.
- **Worse:** distance to all real ECGs, which includes artifact ECGs, rose from 3.65 to 4.04, and its spread across samples is large.
- **Not fixed:** amplitude spread (about 7% too wide on training requests, 13% on the development set) and T V1 in teenagers. Fixing them needs a change to the network, for example more training seeds averaged, longer training, or guidance applied to the amplitude targets only. A further prior tweak won't do it.

**Overfitting note:** no setting was tuned on gen_val in this round. The development data has still been looked at many times, so these numbers stay exploratory until the hold-out test.
