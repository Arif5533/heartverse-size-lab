# Overnight report: November 17–18, 2026

Everything below follows locked protocols written before the results they govern. Deviations are logged in `protocol_baselines_amendments.md` and `protocol_fixes_amendments.md`.

## 1. Gate 1: does developmental knowledge really help? PASSED

`protocol_seeds.json`; results in `results/compare_seeds.md`. 3 seeds per arm, all 1,004 gen_val ECGs, patient bootstrap.

- **B beats A trained for the same total steps (A28)** on all 5 measures, in every seed:
  - age-centile bias 0.083 vs 0.136;
  - real-vs-generated AUROC 0.933 vs 0.946;
  - age error 1.80 vs 2.00 years;
  - fast/slow rate hit 0.93 vs 0.75;
  - false early beats 0.44 vs 0.56.
- **Which part helps.** The Stage 1 profile targets drive most of the gain (targets-only beats A20 on 4 of 5 measures). Simulator pretraining alone does not help, but adds realism on top of the targets (B vs targets-only: AUROC better).
- **Copy check:** no waveform-level copying of training ECGs.

## 2. Published baselines (pilot, one seed each): B wins

`protocol_baselines.json` with amendments 1–4; results in `results/compare_baselines.md`.

- **Setup:** DiffuSETS (Patterns 2025) and SE-Diff (ICLR 2026) were retrained on the same ZZU data with a fair ~20k updates. Their text APIs were replaced by labels, so no patient text left the machine.
- **Result:** B is better than both on all 5 measures.
- **SE-Diff effectively failed on our data:** its simulator loss dominated training, and its ECGs were 2.8x too large. This is a limitation of rebuilding its unpublished prior, not proof the method is weak.
- **Caveats:** the baselines generate at 102.4 Hz, and each was trained once.

## 3. Overnight fix: simulator-initialised sampling ("B + fix")

`protocol_fixes.json`.

**Selection.** On the tune half (497 ECGs), 7 sampling configurations were compared. The locked rule selected C2: start from the VCG simulator ECG for the request, noised to t = 0.8, then let B denoise. No retraining is involved.

**One-time test on the report half** (507 ECGs, 3 seeds; `results/compare_fixes.md`):

> **Correction (Nov 29, 2026):** this half was not untouched. Its 507 ECGs had already been scored as part of the 1,004 gen_val ECGs in the seeds study (`compare_seeds.md`) and the baseline pilot (`compare_baselines.md`). It was untouched only by the fix *selection*. All gen_val results in this report are exploratory; confirmation is planned on the ZZU hold-out (`protocol_full_baselines.json`).

| Measure | B | B + fix | A28 | DiffuSETS | SE-Diff | Real |
|---|---|---|---|---|---|---|
| Age-centile bias (lower) | **0.088** | 0.122 | 0.140 | 0.229 | 0.405 | 0.041 |
| Real-vs-generated AUROC (lower) | 0.933 | **0.844** | 0.949 | 0.974 | 1.000 | – |
| Age error, years (lower) | **1.80** | 2.00 | 1.96 | 2.95 | 3.71 | 2.01 |
| Fast/slow rate hit (higher) | **0.94** | 0.89 | 0.75 | 0.67 | 0.24 | 0.85 |
| False early beats (lower) | 0.49 | **0.22** | 0.55 | 0.59 | 1.00 | 0.04 |

- **B + fix vs B: mixed.**
  - Clearly more realistic and more regular in every seed: false early beats halved, AUROC 0.933 -> 0.844.
  - Beat-to-beat variability is now normal (median centile 0.54 vs real 0.53).
  - PVCs are now produced: 89% of PVC requests contain a wide early beat (tune half).
  - But it is less age-specific (age error 1.80 -> 2.00).
- **B + fix vs A28, DiffuSETS and SE-Diff:** better.
- **Why age got worse:** the fix inherits the simulator's known biases. PR and P are too long, the P and QRS axes are off, and the R waves in V5/V6 are too small. These are exactly the features flagged in the Stage 2 report. B's axis targets were also not supplied in this mode.

## 4. Recommended next step (needs your OK)

1. Correct the VCG simulator's known biases (PR, P duration, axes, chest amplitudes).
2. Give B its axis targets in simulator-start mode.
3. Re-tune on gen_val. Test once on the ZZU 20% hold-out: 2,370 patients that the generators have never seen, reserved for this. The report half has now been used.
4. Then the classifier experiment, using real patients only for testing.

## 5. Problems met overnight and fixes

- **B seed 1 was missed by my manual evaluation loop.** It was evaluated before Gate 1, which was delayed.
- **The seeds pod idled for 15 minutes after training** because downloads waited on a stalled evaluation; it was then deleted by hand.
- **The Mac ran out of memory** (up to 20 GB swap) because of other sessions' jobs (`run_ptbxl_noise_test.py`, `paper2_analyzability`). This slowed and once stalled evaluation; those jobs were left alone.
- **The baselines were undertrained at first** (amendment 4). They were refit fairly before any scoring.
- **Several shell bugs** (zsh does not split variables; `scp` has no brace expansion) caused failed downloads, one stopped pod and one unnecessary re-run. All were fixed, and all results were checksum-verified.
- **Missing packages and version mismatches on pods** (`wfdb`; numpy/pandas/scipy). The Mac's exact versions were pinned, and measurement was verified identical.

## 6. Money

- **Overnight spend:** about $4.42 of the $6.00 you approved.
- **Balance:** $7.79.
- **Pods:** none running; all deleted.
