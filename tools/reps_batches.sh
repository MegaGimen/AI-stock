#!/bin/bash
# Haiku replicate runs in batches of 4 (each batch is a fresh queue.py process, so its memory is released). 2026-12-19
cd /home/research/AI-stock
for B in "d-mirror-5 d-mirror-6 d-mirror-7 d-mirror-8" "e-mirror-5 e-mirror-6 e-mirror-7 e-mirror-8" \
         "e-drift-5 e-drift-6 e-drift-7 e-drift-8" "c-drift-5 c-drift-6 c-drift-7 c-drift-8" \
         "b-mirror-5 b-mirror-6 b-mirror-7 b-mirror-8" "c-mirror-5 c-mirror-6 c-mirror-7 c-mirror-8"; do
  for attempt in $(seq 1 50); do
    AISTOCK_OOM_SCORE_ADJ=1000 choom -n 1000 -- python3 sim/queue.py $B --slots 1 --cooldown 3600 --disk-budget-gb 35 \
      --hold-file runs/reps.hold >> runs/reps.console.log 2>&1
    python3 - "$B" <<'PY' && break
import json, sys
sys.exit(0 if all(json.load(open(f"runs/{r}/host/state.json"))["done"] for r in sys.argv[1].split()) else 1)
PY
    echo "[$(date +%T)] batch not finished ($B), restarting in 60 s" >> runs/reps.console.log; sleep 60
  done
done
echo "[$(date +%T)] all replicate batches finished" >> runs/reps.console.log
