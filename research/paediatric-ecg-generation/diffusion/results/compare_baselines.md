# Gate 3 pilot: B vs published baselines (pre-specified, protocol_baselines.json)

| Measure (better) | B | DiffuSETS | SE-Diff | VCG simulator | ECGSYN |
|---|---|---|---|---|---|
| age_centile_bias (lower) | 0.083 [0.077, 0.101] | 0.221 [0.202, 0.241] | 0.402 [0.386, 0.414] | 0.077 [0.064, 0.108] | 0.384 [0.381, 0.391] |
| real_vs_generated_auroc (lower) | 0.933 [0.922, 0.943] | 0.971 [0.964, 0.977] | 1.000 [1.000, 1.000] | 0.899 [0.885, 0.912] | 1.000 [1.000, 1.000] |
| age_mae_years (lower) | 1.803 [1.728, 1.880] | 2.867 [2.712, 3.014] | 3.740 [3.565, 3.905] | 2.241 [2.142, 2.341] | 2.967 [2.816, 3.117] |
| rate_rhythm_adherence (higher) | 0.932 [0.906, 0.955] | 0.708 [0.648, 0.765] | 0.241 [0.201, 0.282] | 0.896 [0.857, 0.935] | 0.979 [0.964, 0.994] |
| false_early_beats_normal (lower) | 0.435 [0.391, 0.480] | 0.630 [0.550, 0.712] | 1.000 [1.000, 1.000] | 0.188 [0.129, 0.253] | 0.000 [0.000, 0.000] |

## B vs DiffuSETS: **PASS: B not clearly worse**

| Measure | B minus baseline [95% CI] | Verdict |
|---|---|---|
| age_centile_bias | -0.138 [-0.157, -0.111] | B better |
| real_vs_generated_auroc | -0.037 [-0.048, -0.027] | B better |
| age_mae_years | -1.063 [-1.200, -0.924] | B better |
| rate_rhythm_adherence | +0.225 [+0.167, +0.281] | B better |
| false_early_beats_normal | -0.195 [-0.287, -0.106] | B better |

## B vs SE-Diff: **PASS: B not clearly worse**

| Measure | B minus baseline [95% CI] | Verdict |
|---|---|---|
| age_centile_bias | -0.319 [-0.330, -0.293] | B better |
| real_vs_generated_auroc | -0.067 [-0.078, -0.057] | B better |
| age_mae_years | -1.937 [-2.110, -1.754] | B better |
| rate_rhythm_adherence | +0.691 [+0.646, +0.733] | B better |
| false_early_beats_normal | -0.565 [-0.609, -0.520] | B better |
