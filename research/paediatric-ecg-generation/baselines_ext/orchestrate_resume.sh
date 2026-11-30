#!/bin/bash
# Resume monitoring of the running pilot pod with the cost guard raised to $4.00 (user approved, Nov 18 ~01:30).
# Same steps as orchestrate_pilot_now.sh from "pilot started" onwards; the pod is not touched on (re)start.
set -u
BASE=/Users/arifhossen/Documents/Heartverse/experiments;DIFF=$BASE/diffusion;EXT=$BASE/baselines_ext
KEY=$HOME/.ssh/runpod_ed25519;O="-i $KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o ServerAliveInterval=30"
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
balance(){ runpodctl user 2>/dev/null | /usr/bin/python3 -c "import sys,json;print(json.load(sys.stdin)['clientBalance'])" 2>/dev/null || echo 99; }
cd $DIFF || exit 1
POD=8i3qppahjm8rbg;IP=47.47.180.106;PORT=11876;COST=0.89;CREATED=$(date -j -f '%Y-%m-%d %H:%M:%S' '2026-11-17 23:33:29' +%s)
S="ssh $O -p $PORT root@$IP";C="scp -q $O -P $PORT"
log "monitor resumed with cost guard \$4.00"
fails=0
while true; do
  sleep 120
  spent=$(/usr/bin/python3 -c "print(round(($(date +%s)-$CREATED)/3600*$COST,2))");bal=$(balance)
  if /usr/bin/python3 -c "import sys;sys.exit(0 if $spent>4.00 or $bal<0.50 else 1)"; then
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
