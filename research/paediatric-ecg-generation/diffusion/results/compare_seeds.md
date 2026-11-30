# A vs B across seeds (pre-specified, protocol_seeds.json)

1004 gen_val records, 828 patients, seeds [20261028, 1, 2], 2000 patient-bootstrap resamples.

| Measure (better) | A20 | A28 | B | Bt | As | Real |
|---|---|---|---|---|---|---|
| age_centile_bias (lower) | 0.132 [0.123, 0.143] | 0.136 [0.129, 0.147] | 0.083 [0.077, 0.101] | 0.087 [0.081, 0.102] | 0.133 [0.122, 0.144] | 0.023 |
| real_vs_generated_auroc (lower) | 0.952 [0.942, 0.959] | 0.946 [0.938, 0.955] | 0.933 [0.922, 0.943] | 0.944 [0.933, 0.952] | 0.947 [0.938, 0.955] | nan |
| age_mae_years (lower) | 2.051 [1.963, 2.138] | 2.001 [1.915, 2.094] | 1.803 [1.728, 1.880] | 1.775 [1.704, 1.849] | 2.073 [1.991, 2.156] | 2.036 |
| rate_rhythm_adherence (higher) | 0.702 [0.665, 0.739] | 0.748 [0.710, 0.785] | 0.932 [0.906, 0.955] | 0.913 [0.883, 0.938] | 0.725 [0.687, 0.761] | 0.828 |
| false_early_beats_normal (lower) | 0.621 [0.577, 0.667] | 0.561 [0.516, 0.607] | 0.435 [0.391, 0.480] | 0.470 [0.423, 0.514] | 0.511 [0.460, 0.562] | 0.084 |

## B vs A28: primary: full method vs compute-matched age-only -> **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.053 [-0.064, -0.034] | True | better |
| real_vs_generated_auroc | -0.013 [-0.021, -0.006] | True | better |
| age_mae_years | -0.198 [-0.286, -0.111] | True | better |
| rate_rhythm_adherence | +0.184 [+0.143, +0.222] | True | better |
| false_early_beats_normal | -0.126 [-0.189, -0.059] | True | better |

## B vs A20: B vs original A -> **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.049 [-0.060, -0.030] | True | better |
| real_vs_generated_auroc | -0.018 [-0.026, -0.011] | True | better |
| age_mae_years | -0.248 [-0.335, -0.160] | True | better |
| rate_rhythm_adherence | +0.230 [+0.187, +0.271] | True | better |
| false_early_beats_normal | -0.186 [-0.250, -0.123] | True | better |

## Bt vs A20: profile targets alone (20k vs 20k) -> **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.045 [-0.055, -0.027] | True | better |
| real_vs_generated_auroc | -0.008 [-0.014, -0.002] | False | no clear difference |
| age_mae_years | -0.277 [-0.362, -0.194] | True | better |
| rate_rhythm_adherence | +0.211 [+0.169, +0.251] | True | better |
| false_early_beats_normal | -0.152 [-0.214, -0.087] | True | better |

## As vs A28: simulator pretraining alone (28k vs 28k) -> **not better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.003 [-0.019, +0.009] | False | no clear difference |
| real_vs_generated_auroc | +0.001 [-0.004, +0.005] | False | no clear difference |
| age_mae_years | +0.072 [+0.003, +0.147] | False | worse |
| rate_rhythm_adherence | -0.023 [-0.065, +0.016] | False | no clear difference |
| false_early_beats_normal | -0.050 [-0.120, +0.020] | False | no clear difference |

## B vs Bt: adding simulator pretraining to targets -> **mixed**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.004 [-0.014, +0.009] | False | no clear difference |
| real_vs_generated_auroc | -0.010 [-0.015, -0.006] | True | better |
| age_mae_years | +0.029 [-0.031, +0.092] | False | no clear difference |
| rate_rhythm_adherence | +0.020 [-0.011, +0.047] | False | no clear difference |
| false_early_beats_normal | -0.035 [-0.092, +0.023] | False | no clear difference |

## B vs As: adding targets to simulator pretraining -> **better**

| Measure | Difference [95% CI] | Every seed | Verdict |
|---|---|---|---|
| age_centile_bias | -0.050 [-0.061, -0.029] | True | better |
| real_vs_generated_auroc | -0.014 [-0.022, -0.007] | True | better |
| age_mae_years | -0.270 [-0.356, -0.187] | True | better |
| rate_rhythm_adherence | +0.207 [+0.163, +0.250] | True | better |
| false_early_beats_normal | -0.076 [-0.139, -0.005] | False | no clear difference |
