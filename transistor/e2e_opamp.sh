#!/bin/bash
# End-to-end timing of the transistor flow for one Atelier opamp run, into a fresh cell.
# usage: e2e_opamp.sh RUN_TAG SPEC CELL CL_pF
set -u
TAG=$1; SPEC=$2; CELL=$3; CL=$4
cd ~/atelier_repro/transistor
PY=../.venv/bin/python; PV=~/Cadence_Work/ATELIER_REPRO_work/pv
LOG=$PWD/final/${CELL}_e2e_timing.log; mkdir -p final; : > $LOG
T0=$(date +%s)
step() { local s=$(date +%s); "$@" > /dev/null 2>&1; local rc=$?; echo "$(date '+%F %T') $(( $(date +%s) - s ))s rc=$rc :: $*" | tee -a $LOG; }
step env ROBUST=1 $PY -W ignore tx_refine.py $TAG $SPEC
step env ROBUST=1 PARA=1 START=runs/${TAG}_robust/refined.json $PY -W ignore tx_refine.py $TAG $SPEC
R=runs/${TAG}_robust_para/refined.json
step $PY -W ignore final_flow.py $R $CELL $CL sch tb sim
step $PY -W ignore final_flow.py $R $CELL $CL lay drc lvs
step $PV/runqrc.sh $CELL $PWD/final/$CELL/pv
step $PY pex2scs.py final/$CELL/pv/$CELL.pex final/$CELL/pv/${CELL}_pex.scs runs/${TAG}_robust_para/layout_$CELL.json $R
step env PEX=$PWD/final/$CELL/pv/${CELL}_pex.scs $PY -W ignore final_flow.py $R $CELL $CL sim
echo "TOTAL $(( $(date +%s) - T0 ))s" | tee -a $LOG
