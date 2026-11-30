# Overnight fix: final test on the report half (protocol_fixes.json)

507 ECGs, 423 patients; B, Bfix and A28 averaged over 3 seeds; baselines 1 pilot seed.

| Measure (better) | B | Bfix | A28 | DiffuSETS | SE-Diff | Real |
|---|---|---|---|---|---|---|
| age_centile_bias (lower) | 0.088 [0.083, 0.113] | 0.122 [0.098, 0.149] | 0.140 [0.128, 0.154] | 0.229 [0.201, 0.263] | 0.405 [0.383, 0.413] | 0.041 |
| real_vs_generated_auroc (lower) | 0.933 [0.918, 0.946] | 0.844 [0.821, 0.867] | 0.949 [0.937, 0.960] | 0.974 [0.966, 0.982] | 1.000 [1.000, 1.000] | nan |
| age_mae_years (lower) | 1.802 [1.694, 1.915] | 1.997 [1.859, 2.140] | 1.963 [1.840, 2.096] | 2.948 [2.729, 3.186] | 3.705 [3.494, 3.920] | 2.014 |
| rate_rhythm_adherence (higher) | 0.938 [0.905, 0.967] | 0.888 [0.830, 0.943] | 0.752 [0.691, 0.813] | 0.670 [0.589, 0.755] | 0.243 [0.181, 0.309] | 0.850 |
| false_early_beats_normal (lower) | 0.488 [0.417, 0.557] | 0.216 [0.124, 0.311] | 0.554 [0.482, 0.620] | 0.592 [0.474, 0.709] | 1.000 [1.000, 1.000] | 0.042 |

## Bfix vs B: **mixed**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | +0.034 [-0.004, +0.056] | False | no clear difference |
| real_vs_generated_auroc | -0.088 [-0.112, -0.066] | True | better |
| age_mae_years | +0.195 [+0.046, +0.337] | False | worse |
| rate_rhythm_adherence | -0.050 [-0.120, +0.016] | False | no clear difference |
| false_early_beats_normal | -0.272 [-0.396, -0.143] | True | better |

## Bfix vs A28: **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.018 [-0.047, +0.011] | True | no clear difference |
| real_vs_generated_auroc | -0.105 [-0.128, -0.082] | True | better |
| age_mae_years | +0.033 [-0.125, +0.185] | False | no clear difference |
| rate_rhythm_adherence | +0.136 [+0.053, +0.218] | True | better |
| false_early_beats_normal | -0.338 [-0.454, -0.216] | True | better |

## Bfix vs DiffuSETS: **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.107 [-0.150, -0.066] | True | better |
| real_vs_generated_auroc | -0.130 [-0.153, -0.107] | True | better |
| age_mae_years | -0.951 [-1.190, -0.723] | True | better |
| rate_rhythm_adherence | +0.218 [+0.127, +0.307] | True | better |
| false_early_beats_normal | -0.376 [-0.532, -0.217] | True | better |

## Bfix vs SE-Diff: **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.283 [-0.307, -0.245] | True | better |
| real_vs_generated_auroc | -0.156 [-0.179, -0.133] | True | better |
| age_mae_years | -1.708 [-1.959, -1.459] | True | better |
| rate_rhythm_adherence | +0.645 [+0.565, +0.725] | True | better |
| false_early_beats_normal | -0.784 [-0.876, -0.689] | True | better |

## B vs A28: **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.052 [-0.061, -0.025] | True | better |
| real_vs_generated_auroc | -0.017 [-0.027, -0.006] | True | better |
| age_mae_years | -0.162 [-0.273, -0.046] | True | better |
| rate_rhythm_adherence | +0.186 [+0.120, +0.250] | True | better |
| false_early_beats_normal | -0.066 [-0.169, +0.041] | True | no clear difference |
