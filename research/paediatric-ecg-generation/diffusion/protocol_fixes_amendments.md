# Amendments to protocol_fixes.json

## 1. Package versions on the tuning pod (2026-11-18 08:33 UTC)

- **Problem:** the first sweep attempt failed. With the pod's newer packages (numpy 2.5, pandas 3.1, scipy 1.18), features.py marked every ECG as not measured.
- **Fix:** the Mac's exact versions were installed on the pod (numpy 2.0.2, pandas 2.3.3, scipy 1.13.1, scikit-learn 1.6.1, neurokit2 0.2.10). A test ECG then measured identically on the pod and the Mac (HR 94.637, QRS 60 ms, ok).
- **Unchanged:** no results existed from the failed attempt, and the configurations and selection rule are as locked.

## 2. Final comparison script written before the sweep finished (2026-11-18 08:34 UTC)

compare_fixes.py (sha256 prefix b0273422085d14c7) implements 'final_test'. It was written before the selection was made. Of the sweep results, only the C0 (reference) values had been displayed, while starting the pod.
