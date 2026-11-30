#!/bin/bash
# Stop this pod 1.6 hours after start, whatever happens on the Mac side (pod-side safety cap).
export $(tr '\0' '\n' < /proc/1/environ | grep -E '^RUNPOD_(POD_ID|API_KEY)=')
echo "hard cap armed for pod ${RUNPOD_POD_ID:-UNKNOWN}; api key ${RUNPOD_API_KEY:+present}"
sleep 5760
runpodctl stop pod "$RUNPOD_POD_ID"
