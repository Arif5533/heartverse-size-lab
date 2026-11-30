# Train diffusion arm B on RunPod

Bundle: `runpod_B.tar.gz` (968 MB). SHA-256:
`cd58a76003aa0ef178478d0a677778f7439c5696d67bdf8ddfb48c4d8446779b`

What is inside: `train.py`, `model.py`, the B training data (`data/`, ZZU development patients and simulated ECGs only; no held-out patients), `run_B.sh` and `SHA256SUMS`.

Settings are the same as for arm A: same network, batch 32, learning rate 2e-4, EMA 0.999 and 20,000 real-data steps. Arm B also does 8,000 simulator pretraining steps first. The only difference from A is the hardware: an NVIDIA GPU instead of the Mac GPU.

Smoke test, Nov 17 2026: the bundle unpacked, all checksums passed, and a 2+2-step B run completed on the Mac. The CUDA path itself has not been tested, so `run_B.sh` checks for it and stops if it is missing.

## 1. Create the pod (you)
- GPU: any recent NVIDIA GPU. The model is small (14.1 M parameters, batch 32), so 16–24 GB of GPU memory is plenty.
- Template: an official RunPod PyTorch 2.x template.
- Disk: at least 10 GB, mounted at `/workspace`.

## 2. Upload the bundle
Choose one:
- **runpodctl:** on the Mac, run `runpodctl send runpod_B.tar.gz`. It prints a code. In the pod terminal, run `runpodctl receive <code>`.
- **Jupyter:** open JupyterLab in the pod and upload the file into `/workspace`.

These upload options come from memory, not from checking RunPod's current docs. Use whatever transfer method your pod offers.

## 3. Run (pod terminal)
```bash
cd /workspace && mkdir -p heartverse_B && tar xzf runpod_B.tar.gz -C heartverse_B && cd heartverse_B
bash run_B.sh
tail -f runs_B.log
```
- A log line appears every 200 steps, with validation loss every 1,000. Steps 1–8,000 are `"phase": "sim"`, and steps 8,001–28,000 are `"phase": "real"`.
- Checkpoints are saved every 2,000 steps in `runs/B/`.
- If the pod restarts, run `bash run_B.sh --resume`.
- Training is finished when `runs/B/log.json` exists and the last log line shows step 28000.

## 4. Bring the results back
```bash
tar czf B_results.tar.gz runs/B runs_B.log
```
Download `B_results.tar.gz` with Jupyter or `runpodctl send`, and put it in `experiments/diffusion/` on the Mac. Then unpack it there without overwriting the old Mac log:
```bash
tar xzf B_results.tar.gz runs/B
tar xzf B_results.tar.gz -O runs_B.log > runs_B_runpod.log
```
Then tell Claude, and the evaluation of A and B will run on the Mac.

**Stop or terminate the pod when you are done. Billing continues while it runs.**
