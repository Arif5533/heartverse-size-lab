#!/usr/bin/env bash
# Pod pilot (development data only): DiffuSETS, published adult model, fine-tuned on ZZU gen_train, one seed;
# one generated ECG per gen_val request with the same heart rates as B*_pop; measured with measure_full.
#   bash pod_diffusets.sh     (from experiments/baselines_ext on the pod; status in pod_ds_status)
cd "$(dirname "$0")"; B=$PWD; S=$B/pod_ds_status; LOG=$B/pod_ds.log
note () { echo "$(date -u +%H:%M:%S) $*" >> $S; }
fail () { note "FAILED: $*"; exit 1; }
note "start"
pip install -q --break-system-packages "numpy==2.0.2" "scipy==1.13.1" "pandas==2.3.3" "scikit-learn==1.6.1" wfdb "neurokit2==0.2.10" diffusers matplotlib tqdm requests >> $LOG 2>&1
python -c "import torch,diffusers;assert torch.cuda.is_available();print('cuda ok, diffusers',diffusers.__version__)" >> $LOG 2>&1 || fail "no CUDA or diffusers"
# 1. the authors' published adult model (MIT licence), straight onto the pod
mkdir -p prerequisites && cd prerequisites
wget -q -O prerequisites.zip "https://huggingface.co/PKUDigitalHealth/DiffuSETS_KT/resolve/main/prerequisites.zip" || fail "download of DiffuSETS_KT prerequisites.zip"
note "downloaded prerequisites.zip sha256 $(sha256sum prerequisites.zip | cut -c1-64) bytes $(stat -c %s prerequisites.zip)"
python -c "import zipfile;z=zipfile.ZipFile('prerequisites.zip');print(z.namelist());z.extractall('.')" >> $LOG 2>&1 || fail "unzip"
U=$(find "$PWD" -name "unet_model.pth" | head -1); [ -n "$U" ] || fail "no unet_model.pth in the authors' file: $(find . -type f | head -8 | tr '\n' ' ')"
export PREREQ=$(dirname "$U"); cd $B; note "weights in $PREREQ: $(ls $PREREQ | tr '\n' ' ')"
python - >> $LOG 2>&1 <<'PY' || fail "published weights do not load (see pod_ds.log)"
import os,sys,torch
sys.path.insert(0,'DiffuSETS');from unet.unet_conditional import ECGconditional;from vae.vae_model import VAE_Encoder,VAE_Decoder
P=os.environ['PREREQ'];u=ECGconditional(1000,kernel_size=7,num_levels=7,n_channels=4,text_embed_dim=8192);u.load_state_dict(torch.load(os.path.join(P,'unet_model.pth'),map_location='cpu'))
ck=torch.load(os.path.join(P,'vae_model.pth'),map_location='cpu');print('vae keys',list(ck.keys()));VAE_Decoder().load_state_dict(ck['decoder']);assert 'encoder' in ck,'NO_ENCODER';VAE_Encoder().load_state_dict(ck['encoder'])
print('published U-Net and VAE (encoder + decoder) load; U-Net params',sum(p.numel() for p in u.parameters()))
PY
note "published weights load (U-Net, VAE encoder and decoder)"
# 2. conditioning: the authors' text embeddings if their service answers, otherwise a learned label layer
ARM=diffusets_finetune_lab
if curl -s -m 15 -o /dev/null https://kidneytalk.bjmu.edu.cn/; then
  timeout 300 python -W ignore full_baselines.py embed_phrases >> $LOG 2>&1 && [ -s zzu/text_embed_kt.json ] && ARM=diffusets_finetune
fi
note "conditioning arm: $ARM"
# 3. fine-tune, generate, measure
python -W ignore -u full_baselines.py train $ARM --seed 20261028 >> $LOG 2>&1 || fail "training"
note "trained"
HR_SOURCE=population python -W ignore full_baselines.py generate $ARM --set gen_val --seed 20261028 --j 0 --samples 0 >> $LOG 2>&1 || fail "generation"
note "generated"
cd ../diffusion/full
for f in out/gen_val/DiffuSETS_finetune*/s0_k0.npy; do python -W ignore measure_full.py "$f" sets/gen_val/requests.csv "${f%.npy}.csv" >> $LOG 2>&1 || fail "measurement"; done
note "ALL DONE"
