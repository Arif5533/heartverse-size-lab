# Pod run 1: original vs improved arms (development data, exploratory)

One training seed, one sample per request, backup encoder. Lower is better unless marked.

| Arm | Distance to real (all) | Distance (clean real only) | Recall ↑ | Precision ↑ | Waveform AUROC | False early beats (normal) | RMSSD normal, ms | PVC requests with PVC ↑ | PAC requests with PAC ↑ | Age-centile bias |
|---|---|---|---|---|---|---|---|---|---|---|
| A28 (original, no knowledge) | 10.8 | 11.1 | 0.81 | 0.90 | 0.876 | 0.55 | 125 | 0.28 | 0.77 | 0.135 |
| B (original, profile targets) | 11.6 | 10.7 | 0.75 | 0.91 | 0.884 | 0.37 | 94 | 0.14 | 0.59 | 0.084 |
| B + real-child targets | 5.7 | 5.4 | 0.82 | 0.92 | 0.841 | 0.47 | 102 | 0.16 | 0.67 | 0.115 |
| B + simulator start | 7.5 | 7.1 | 0.81 | 0.91 | 0.876 | 0.21 | 43 | 0.74 | 0.90 | 0.085 |
| VCG simulator alone | 7.1 | 6.6 | 0.78 | 0.88 | 0.996 | 0.22 | 42 | 0.80 | 0.97 | 0.092 |
| A* (new: rhythm + clean scale) | 6.8 | 6.7 | 0.80 | 0.91 | 0.824 | 0.06 | 37 | 0.48 | 1.00 | 0.047 |
| B* (new, profile targets + developmental rhythm) | 9.1 | 7.9 | 0.82 | 0.92 | 0.826 | 0.05 | 33 | 0.48 | 0.95 | 0.038 |
| B* + real-child targets and rhythm | 3.6 | 4.1 | 0.82 | 0.90 | 0.786 | 0.06 | 37 | 0.54 | 0.97 | 0.067 |
| *Real children* | *4.4 (floor)* | – | – | – | – | *0.08* | *42* | *0.34* | *0.46* | *0.025* |

## Distance to real by age band (all real ECGs)

| Arm | 1-2 | 3-5 | 6-9 | 10-14 |
|---|---|---|---|---|
| A28 (original, no knowledge) | 15.8 | 9.2 | 8.0 | 10.3 |
| B (original, profile targets) | 17.3 | 7.3 | 9.5 | 12.3 |
| B + real-child targets | 11.2 | 5.2 | 3.7 | 2.8 |
| B + simulator start | 11.5 | 5.4 | 7.3 | 6.0 |
| VCG simulator alone | 11.4 | 5.8 | 6.0 | 5.0 |
| A* (new: rhythm + clean scale) | 9.9 | 4.3 | 6.6 | 6.5 |
| B* (new, profile targets + developmental rhythm) | 12.9 | 4.9 | 9.5 | 9.3 |
| B* + real-child targets and rhythm | 7.1 | 3.2 | 2.5 | 1.6 |
| *Real training children (floor)* | 10.8 | 3.6 | 2.1 | 1.0 |
