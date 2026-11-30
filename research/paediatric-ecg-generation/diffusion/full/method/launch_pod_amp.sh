#!/usr/bin/env bash
# Mac side of pod run 3 (amplitude-target retrain of B*): rent one RTX 4090, upload code + development data, run
# pod_amp.sh, watch it with a cost guard, download the results, delete the pod.   (log: pod_amp_launch.log)
# Guard: stop work and delete the pod if this run's spend exceeds $MAX_SPEND or the balance falls below $MIN_BAL.
# User approved the amplitude-target retrain (about $0.60) on Nov 30, 2026.
MAX_SPEND=1.30; MIN_BAL=0.60
export PATH="$HOME/.local/bin:$PATH"
EXP=/Users/arifhossen/Documents/Heartverse/experiments; M=$EXP/diffusion/full/method; LOG=$M/pod_amp_launch.log
KEY=$HOME/.ssh/runpod_ed25519;O="-i $KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o ServerAliveInterval=30"
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $LOG; }
balance(){ runpodctl user 2>/dev/null | /usr/bin/python3 -c "import sys,json;print(json.load(sys.stdin)['clientBalance'])" 2>/dev/null || echo 99; }
cd $EXP || exit 1
log "start; balance \$$(balance)"
PK=$(cat $KEY.pub);ENV=$(/usr/bin/python3 -c "import json,sys;print(json.dumps({'PUBLIC_KEY':sys.argv[1]}))" "$PK")
POD="";IP="-";PORT="-";COST=0.89
for try in 1 2 3; do
  CLOUD=SECURE   # Community pods never opened SSH (3 tries, Nov 29)
  out=$(runpodctl pod create --name heartverse-amp --image runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404 --gpu-id "NVIDIA GeForce RTX 4090" \
        --cloud-type $CLOUD --container-disk-in-gb 20 --volume-in-gb 10 --ports '22/tcp' --env "$ENV" --wait --wait-timeout 5m 2>&1)
  read POD IP PORT COST <<<"$(echo "$out" | /usr/bin/python3 -c "
import sys,json,re;t=sys.stdin.read();i=t.find('{')
try:d=json.loads(t[i:]);print(d.get('id') or '-',(d.get('ssh') or {}).get('ip') or '-',(d.get('ssh') or {}).get('port') or '-',d.get('costPerHr') or 0.89)
except Exception:
  m=re.search(r'pod ([a-z0-9]{10,})',t);print(m.group(1) if m else '-','-','-',0.89)")"
  if [ "$IP" != "-" ] && [ "$PORT" != "-" ]; then log "pod $POD ($CLOUD RTX 4090) ready at \$$COST/h (try $try)"; break; fi
  [ "$POD" != "-" ] && [ -n "$POD" ] && runpodctl pod delete $POD >/dev/null 2>&1 && log "deleted pod $POD (no SSH)"
  log "no $CLOUD RTX 4090 with SSH (try $try/3): $(echo "$out" | tail -n 1 | cut -c1-140)"; POD=""; sleep 20
done
[ -n "$POD" ] && [ "$IP" != "-" ] || { log "NO POD RENTED; nothing spent."; exit 5; }
CREATED=$(date +%s);S="ssh $O -p $PORT root@$IP";R=/workspace/hv/experiments
finish(){ runpodctl pod delete $POD >/dev/null 2>&1 && log "pod $POD deleted; balance now \$$(balance)" || log "WARNING: could not delete pod $POD - delete it by hand"; }
for i in 1 2 3 4 5 6; do $S 'echo ok' >/dev/null 2>&1 && break; sleep 10; done
# stage 1: everything except the simulator pretraining data
STAGE1="diffusion/model.py diffusion/train.py diffusion/sample.py diffusion/targets.py diffusion/evaluate.py diffusion/protocol_full_baselines.json
 diffusion/data/real.npz diffusion/data/real.csv diffusion/data/real_features.csv diffusion/data/protocol.json
 diffusion/full/sets/gen_val
 age-profiles/features.py age-profiles/profiles.py age-profiles/select_cohort.py age-profiles/results/age_profiles.json
 vcg-simulator/simulate.py vcg-simulator/beatmodel.py vcg-simulator/vcg.py vcg-simulator/model vcg-simulator/results/reconstruction.json"
CODE=$(ls diffusion/full/*.py diffusion/full/method/*.py diffusion/full/method/*.sh diffusion/full/method/skeleton_real.npz diffusion/full/method/skeleton_sim.npz)
$S "mkdir -p $R" && COPYFILE_DISABLE=1 tar --no-xattrs -cf - $STAGE1 $CODE 2>/dev/null | $S "tar xf - --no-same-owner --warning=no-unknown-keyword -C $R" \
  && $S "cd $R/diffusion/full/method && (nohup bash pod_amp.sh > pod_amp.out 2>&1 &)" \
  && log "stage 1 uploaded; pod_amp.sh started" || { log "upload/start FAILED"; finish; exit 6; }
COPYFILE_DISABLE=1 tar --no-xattrs -cf - diffusion/data/sim.npz diffusion/data/sim.csv diffusion/data/sim_features.csv | $S "tar xf - --no-same-owner --warning=no-unknown-keyword -C $R && touch $R/diffusion/data/sim.ready" \
  && log "simulator data uploaded" || { log "simulator upload FAILED"; finish; exit 6; }
$S 'cat > /workspace/hardcap.sh; (nohup bash /workspace/hardcap.sh > /workspace/hardcap.log 2>&1 &)' < $M/hardcap_ds.sh && log "pod-side hard stop armed (1.6 h)"
fails=0;last=""
while true; do
  sleep 120
  spent=$(/usr/bin/python3 -c "print(round(($(date +%s)-$CREATED)/3600*$COST,2))");bal=$(balance)
  st=$($S "cat $R/diffusion/full/method/logs_amp/status 2>/dev/null; tail -n 1 $R/diffusion/full/method/logs_amp/run.log 2>/dev/null | cut -c1-150") && fails=0 || { fails=$((fails+1)); log "ssh failed ($fails)"; }
  cur=$(echo "$st" | grep -c "exit");[ "$cur" != "$last" ] && { log "spent ~\$$spent, balance \$$bal | $(echo "$st" | grep '==' | tail -n 1) | $(echo "$st" | tail -n 1)"; last=$cur; }
  if echo "$st" | grep -q -E "ALL DONE|FAILED"; then log "pod finished (spent ~\$$spent)"; break; fi
  if /usr/bin/python3 -c "import sys;sys.exit(0 if ($spent>$MAX_SPEND or $bal<$MIN_BAL) else 1)"; then log "COST GUARD: spent ~\$$spent, balance \$$bal; saving what exists and deleting the pod"; break; fi
  [ $fails -ge 10 ] && { log "pod unreachable for 20 min; deleting it"; finish; exit 8; }
done
# download: checkpoints, logs, generated ECGs (float16) and measurements, into separate local folders
mkdir -p $M/pod3 $EXP/diffusion/full/out/gen_val_pod1
$S "cd $R/diffusion/full/method && tar cf - runs_star/*/ema.pt runs_star/*/config.json runs_star/*/log.json logs_amp pod_amp.out 2>/dev/null" | tar xf - -C $M/pod3 && log "checkpoints and logs downloaded" || log "WARNING: checkpoint download failed"
$S "cd $R/diffusion/full/out/gen_val && tar cf - Bamp_pop/s0_k0.npy Bamp_pop/s0_k0.csv Bamp_pop/s0_k0.json 2>/dev/null" | tar xf - -C $EXP/diffusion/full/out/gen_val_pod1 && log "generated ECGs and measurements downloaded" || log "WARNING: output download failed"
remote=$($S "cd $R/diffusion/full && sha256sum method/runs_star/*/ema.pt out/gen_val/Bamp_pop/s0_k0.npy 2>/dev/null | awk '{print \$1}' | sort | tr '\n' ' '")
local_=$(cd $EXP/diffusion/full && shasum -a 256 method/pod3/runs_star/*/ema.pt out/gen_val_pod1/Bamp_pop/s0_k0.npy 2>/dev/null | awk '{print $1}' | sort | tr '\n' ' ')
if [ -n "$remote" ] && [ "$remote" = "$local_" ]; then log "downloads verified ($(echo $remote | wc -w | tr -d ' ') files)"; finish
else log "DOWNLOAD MISMATCH or nothing to verify; retrying once"; sleep 20
  $S "cd $R/diffusion/full/method && tar cf - runs_star/*/ema.pt runs_star/*/config.json runs_star/*/log.json logs_amp 2>/dev/null" | tar xf - -C $M/pod3
  $S "cd $R/diffusion/full/out/gen_val && tar cf - Bamp_pop/s0_k0.npy Bamp_pop/s0_k0.csv Bamp_pop/s0_k0.json 2>/dev/null" | tar xf - -C $EXP/diffusion/full/out/gen_val_pod1
  log "second download attempt done; deleting pod to stop billing (check files)"; finish; fi
log "END"
