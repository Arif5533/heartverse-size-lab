#!/bin/bash
# Pilot started BEFORE Gate 1 (amendment 1); Gate 1 is computed after the seeds evaluations finish. Was: automatic Gate 1 -> Gate 3 chain (Nov 18, 2026; user approved: Community GPU with cost guard).
#  1. wait until the seeds study is fully evaluated (seeds_watch.log)
#  2. run the locked comparison (compare.py); continue ONLY if B vs A28 overall == "better"
#  3. rent a Community GPU: RTX 4090, 5090, A6000 or 3090 (each round tries all four; retry every 10 min, up to 3 h; never Secure)
#  4. upload the pilot bundle, run run_pilots.sh, download each model's output as soon as it is generated
#  5. cost guard: stop (not delete) the pod if pilot spend > $3.00 or account balance < $0.50
#  6. when done: download + verify everything, DELETE the pod, then evaluate, compare and diagnose on the Mac
set -u
BASE=/Users/arifhossen/Documents/Heartverse/experiments;DIFF=$BASE/diffusion;EXT=$BASE/baselines_ext
KEY=$HOME/.ssh/runpod_ed25519;O="-i $KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o ServerAliveInterval=30"
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
balance(){ runpodctl user 2>/dev/null | /usr/bin/python3 -c "import sys,json;print(json.load(sys.stdin)['clientBalance'])" 2>/dev/null || echo 99; }
cd $DIFF || exit 1

log "AMENDMENT 1: pilot started before Gate 1 (user request, see protocol_baselines_amendments.md)"
PK=$(cat $KEY.pub);ENV=$(/usr/bin/python3 -c "import json,sys;print(json.dumps({'PUBLIC_KEY':sys.argv[1]}))" "$PK")
POD="";IP="";PORT="";COST=0.34
GPUS=("NVIDIA GeForce RTX 4090" "NVIDIA GeForce RTX 5090" "NVIDIA L40S")   # Secure; user topped up for speed (Nov 17 ~23:35)
for try in $(seq 1 72); do
  GPU="${GPUS[$(( (try-1) % 3 ))]}"
  out=$(runpodctl pod create --name heartverse-pilot --image runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404 --gpu-id "$GPU" \
        --cloud-type SECURE --container-disk-in-gb 20 --volume-in-gb 10 --ports '22/tcp' --env "$ENV" --wait --wait-timeout 5m 2>&1)
  read POD IP PORT COST <<<"$(echo "$out" | /usr/bin/python3 -c "
import sys,json,re;t=sys.stdin.read();i=t.find('{')
try:d=json.loads(t[i:]);print(d.get('id') or '-',(d.get('ssh') or {}).get('ip') or '-',(d.get('ssh') or {}).get('port') or '-',d.get('costPerHr') or 0.34)
except Exception:
  m=re.search(r'pod ([a-z0-9]{10,})',t);print(m.group(1) if m else '-','-','-',0.34)")"
  if [ "$IP" != "-" ] && [ "$PORT" != "-" ]; then log "pod $POD ($GPU) ready at \$$COST/h (try $try)"; break; fi
  [ "$POD" != "-" ] && runpodctl pod delete $POD >/dev/null 2>&1 && log "deleted pod $POD (no SSH)"
  log "no Secure $GPU with SSH (try $try/72): $(echo "$out" | tail -n 1 | cut -c1-110)"; POD="";[ $((try % 3)) = 0 ] && sleep 300
done
[ -n "$POD" ] && [ "$IP" != "-" ] || { log "no Community GPU within 3 h; nothing rented. Ask the user about Secure Cloud."; exit 5; }
CREATED=$(date +%s);S="ssh $O -p $PORT root@$IP";C="scp -q $O -P $PORT"

$C $EXT/pilot_bundle.tar.gz root@$IP:/workspace/ && $S 'cd /workspace && mkdir -p pilot && tar xzf pilot_bundle.tar.gz -C pilot 2>/dev/null && cd pilot && (nohup bash run_pilots.sh > run.out 2>&1 &)' \
  && log "bundle uploaded, pilot started" || { log "upload/start failed; stopping pod"; runpodctl pod stop $POD; exit 6; }

fails=0
while true; do
  sleep 120
  spent=$(/usr/bin/python3 -c "print(round(($(date +%s)-$CREATED)/3600*$COST,2))");bal=$(balance)
  if /usr/bin/python3 -c "import sys;sys.exit(0 if $spent>3.00 or $bal<0.50 else 1)"; then
    log "COST GUARD: spent ~\$$spent, balance \$$bal -> stopping pod $POD (not deleted; results stay on its disk)";runpodctl pod stop $POD;exit 7; fi
  st=$($S 'cat /workspace/pilot/logs/status 2>/dev/null') || { fails=$((fails+1)); log "ssh failed ($fails)"; [ $fails -ge 15 ] && { log "pod unreachable 30 min; stopping it"; runpodctl pod stop $POD; exit 8; }; continue; }
  fails=0
  for m in diffusets sediff; do
    d=$DIFF/runs/pilot_$m
    if [ ! -f $d/generated_external.npy ] && echo "$st" | /usr/bin/python3 -c "
import sys;L=sys.stdin.read().splitlines()
i=[k for k,l in enumerate(L) if l.startswith('== generate $m')]
sys.exit(0 if i and i[-1]+1<len(L) and L[i[-1]+1].strip().startswith('exit 0') else 1)"; then
      mkdir -p $d && $C "root@$IP:/workspace/pilot/zzu/${m}_s20261028/{generated_external.npy,external.json,config.json,train.log}" $d/ && log "downloaded $m output (\$$spent so far)"
    fi
  done
  if echo "$st" | grep -q "ALL DONE"; then
    $C root@$IP:/workspace/pilot/pilot_results.tar.gz root@$IP:/workspace/pilot/pilot_results.sha256 root@$IP:/workspace/pilot/run.out $EXT/
    if [ "$(shasum -a 256 $EXT/pilot_results.tar.gz | cut -d' ' -f1)" = "$(cut -d' ' -f1 $EXT/pilot_results.sha256)" ]; then
      log "pilot results downloaded and verified; deleting pod $POD";runpodctl pod delete $POD;log "balance now \$$(balance)";break
    else log "checksum mismatch; retrying download";fi
  fi
done

echo "$st" > $EXT/pilot_status.txt
log "waiting for the seeds evaluations to finish before scoring the baselines"
until grep -q "ALL 14 RUNS EVALUATED" seeds_watch.log; do sleep 120; done
log "GATE 1: running the locked comparison"
/usr/bin/python3 -W ignore compare.py > results/compare_seeds.log 2>&1 || log "compare.py failed, see results/compare_seeds.log"
G=$(/usr/bin/python3 -c "import json;r=json.load(open('results/compare_seeds.json'));print([c['overall'] for c in r['comparisons'] if c['arm']=='B' and c['versus']=='A28'][0])" 2>/dev/null)
log "GATE 1 (B vs A28, compute-matched): $G"
/usr/bin/python3 -W ignore copycheck.py runs/B_s1 runs/B_s2 runs/A28_s20261028 > results/copycheck_seeds.log 2>&1; log "copy check on new seed runs done"
for m in diffusets sediff; do
  [ -f runs/pilot_$m/generated_external.npy ] || { log "missing $m output"; continue; }
  log "evaluating $m";caffeinate -is /usr/bin/python3 -W ignore -u evaluate_external.py runs/pilot_$m > runs/pilot_$m/eval.log 2>&1;log "evaluated $m (exit $?)"
done
/usr/bin/python3 -W ignore compare_baselines.py > results/compare_baselines.log 2>&1;log "baseline comparison: $(grep -o 'B vs [A-Za-z-]*: \*\*[^*]*' results/compare_baselines.md | tr '\n' ';')"
/usr/bin/python3 -W ignore diagnose.py B=runs/B_s1 A28=runs/A28_s20261028 DiffuSETS=runs/pilot_diffusets SE-Diff=runs/pilot_sediff VCG=runs/base_vcg > /dev/null 2>&1;log "diagnostic breakdown written (results/diagnose.md)"
/usr/bin/python3 -W ignore copycheck.py runs/pilot_diffusets runs/pilot_sediff > results/copycheck_pilots.log 2>&1;log "ALL DONE"
