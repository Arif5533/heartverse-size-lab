# Free baseline pilot (development data, exploratory)

One seed, one sample per request, backup encoder. Real-children floor for the distance: about 3.7 (3.2-4.4).

| Model | Distance to real | 1-2 y | 3-5 y | 6-9 y | 10-14 y | Recall | Waveform AUROC | False early beats | PVC ok | PAC ok | Age-centile bias |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B* + population prior (new) | 4.0 | 7.5 | 3.3 | 3.7 | 1.7 | 0.82 | 0.802 | 0.19 | 0.58 | 0.95 | 0.041 |
| B* + population prior, variant | 4.1 | 8.6 | 3.6 | 2.3 | 1.7 | 0.81 | 0.786 | 0.16 | 0.44 | 0.85 | 0.031 |
| B* copying a real child | 3.6 | 7.1 | 3.2 | 2.5 | 1.6 | 0.82 | 0.786 | 0.06 | 0.54 | 0.97 | 0.067 |
| B* + age-profile targets | 9.1 | 12.9 | 4.9 | 9.5 | 9.3 | 0.82 | 0.826 | 0.05 | 0.48 | 0.95 | 0.038 |
| A* (no targets) | 6.8 | 9.9 | 4.3 | 6.6 | 6.5 | 0.80 | 0.824 | 0.06 | 0.48 | 1.00 | 0.047 |
| B (original) | 11.6 | 17.3 | 7.3 | 9.5 | 12.3 | 0.75 | 0.884 | 0.37 | 0.14 | 0.59 | 0.084 |
| A28 (original) | 10.8 | 15.8 | 9.2 | 8.0 | 10.3 | 0.81 | 0.876 | 0.55 | 0.28 | 0.77 | 0.135 |
| VCG simulator alone | 7.1 | 11.4 | 5.8 | 6.0 | 5.0 | 0.78 | 0.996 | 0.22 | 0.80 | 0.97 | 0.092 |
| DiffuSETS adult model, fine-tuned on our children | 8.6 | 12.8 | 8.9 | 5.9 | 6.7 | 0.80 | 1.000 | 0.27 | 0.10 | 0.69 | 0.235 |
| DiffuSETS trained from scratch on our children | 6.0 | 10.4 | 4.3 | 3.7 | 5.8 | 0.79 | 0.981 | 0.63 | 0.10 | 0.79 | 0.221 |
| SE-Diff (our failed rebuild) | 27.4 | 18.1 | 20.3 | 29.6 | 41.6 | 0.04 | 1.000 | 1.00 | 0.78 | 0.92 | 0.402 |
