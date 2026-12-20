#!/bin/bash
# 10 independent comparator runs (skips finished ones)
cd ~/atelier_repro
for i in $(seq 1 10); do
  t=$(printf "runs/COMP_run%02d/state.json" $i)
  [ -f "$t" ] && continue
  .venv/bin/python -W ignore comparator/comparator_atelier.py --run $i > /dev/null 2>&1
  echo "$(date +%H:%M:%S) COMP run $i rc=$?"
done
