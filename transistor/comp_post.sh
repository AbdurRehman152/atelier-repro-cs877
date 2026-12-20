#!/bin/bash
# comparator: layout -> DRC -> LVS -> Quantus -> Spectre-format extracted netlist
C=${1:-COMP_SA}; RUN=${2:-COMP_run02}
cd ~/atelier_repro/transistor
PV=~/Cadence_Work/ATELIER_REPRO_work/pv; D=$PWD/final/$C/pv; mkdir -p $D
../.venv/bin/python -W ignore comp_tx.py $RUN $C lay | grep -i layout
$PV/strmout.sh $C $D >/dev/null; $PV/rundrc.sh $C $D >/dev/null
N=$(grep RULECHECK $D/$C.drc.sum | grep -v "Result      0" | grep -vc STAT); echo "DRC rules with violations: $N"
$PV/mkcdl.sh $C $D >/dev/null; RCDATA=1 $PV/runlvs.sh $C $D >/dev/null; grep "Run Result" $D/$C.rep.cls
$PV/runqrc.sh $C $D | head -1
echo '{"caps": []}' > $D/noinfo.json; echo '{"passives": {}}' > $D/noref.json
../.venv/bin/python pex2scs.py $D/$C.pex $D/${C}_pex.scs $D/noinfo.json $D/noref.json | tail -1
