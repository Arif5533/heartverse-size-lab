# Amendments to protocol_baselines.json

## 1. Pilot started before Gate 1 (2026-11-18 04:27 UTC)

- **Changed:** 'go_ahead_condition' ("Run only if Gate 1 passes"). At the user's request, the pilot runs in parallel with the last seeds-study evaluations, to save about 2 hours.
- **Unchanged:** models, adaptations, code (same hashes), measures, decision rule and analysis.
- **Gate 1** (protocol_seeds.json) is still computed and reported exactly as locked.
- **If Gate 1 does not pass,** the baseline results are reported as descriptive only, and no further baseline study is run on their basis.
- **What was known when the pilot started:** no B vs A28 seed result had been computed. 6 of 14 seed runs had been evaluated, but no comparison had been run.

## 2. Faster data loading for SE-Diff (2026-11-18 06:26 UTC)

- **Change:** zzu_baselines.py load() now reads the arrays once, instead of re-reading the compressed .npz for every training item. Efficiency only: identical data, labels, order and model code. New sha256 81874f1e5be3fb66...; the previous version is kept as zzu_baselines_v1.py.
- **Why:** DiffuSETS trained at about 19 s per epoch instead of the expected ~1.5 s. SE-Diff would then have pushed the pilot past its cost guard.
- **Applied:** to SE-Diff training (not yet started). DiffuSETS training, already running, uses the original loader. Its results are unaffected; it was only slower.

## 3. Missing package; SE-Diff loss scale noted (2026-11-18 06:49 UTC)

- **Missing package:** DiffuSETS generation failed because its sampling code (utils/inference.py) imports wfdb, which was not installed on the pod. wfdb was installed and generation re-run from the saved final DiffuSETS model; nothing else changed. The same fix applies to SE-Diff generation.
- **DiffuSETS checkpoint:** its training loss (~150) never fell below the fixed threshold of 50 in its own training loop, so no "best" checkpoint was saved. The final model is used, as pre-specified.
- **SE-Diff loss scale:** on ZZU, the SE-Diff simulator loss is about 3-5 x 10^8, against a diffusion MSE of about 580, so it dominates training. It is slowly decreasing. Its code applies no weighting, and we run it unchanged, as locked. If SE-Diff performs poorly, this loss scale (from rebuilding its unpublished prior on our data) is a likely cause, and SE-Diff results will be reported with this caveat.

## 4. Fair training length; first pilot runs superseded (2026-11-18 06:55 UTC)

- **Problem:** both papers' recipes specify 200 epochs, on MIMIC-IV-ECG (~800k ECGs): about 78k optimizer updates for DiffuSETS (batch 2048) and ~39k for SE-Diff (batch 4096). On ZZU (8,532 training ECGs), 200 epochs gave only ~1,000 updates. DiffuSETS' training loss stayed ~150, while its own code expects < 50. One summary of its generated ECGs (median lead II peak-to-peak 6.8 mV, about 4-5x real) is consistent with undertraining. No evaluation measures of any baseline have been computed.
- **Decision (user approved):** stop the SE-Diff run and refit both baselines with a comparable number of updates: batch 256, 590 epochs (~20,000 updates, close to B's 28,000). Learning rates, schedules, losses, networks, samplers and training loops are unchanged.
- **Efficiency-only changes:**
  - (a) Batches are assembled with vectorised indexing instead of per-item collation.
  - (b) SE-Diff's per-sample simulator loss is computed in vectorised form. It is mathematically identical, checked numerically against the original function before use.
- **Runs:** the new runs are named *_fair_s20261028 and are the pilot runs analysed. The first DiffuSETS run (1,000 updates) is kept on record and reported as the undertrained recipe, not compared.
