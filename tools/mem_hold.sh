#!/bin/bash
# Pause new agent wakes when memory is low: create the hold file below LOW MB available, remove it above HIGH MB.
# queue.py --hold-file starts no new wakes while the file exists (running wakes finish). 2026-12-19
HOLD=${1:-/home/research/AI-stock/runs/reps.hold}; LOW=${2:-700}; HIGH=${3:-1000}
while true; do
  a=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
  if [ "$a" -lt "$LOW" ] && [ ! -e "$HOLD" ]; then touch "$HOLD"; echo "[$(date +%T)] hold on, avail ${a} MB"; fi
  if [ "$a" -gt "$HIGH" ] && [ -e "$HOLD" ]; then rm -f "$HOLD"; echo "[$(date +%T)] hold off, avail ${a} MB"; fi
  sleep 10
done
