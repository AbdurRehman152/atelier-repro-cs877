#!/usr/bin/env python
"""Parasitic-aware comparator re-sizing: the per-node wiring capacitance extracted (Quantus) from the first layout,
x1.2, is added to the sizing testbench; 100 more simulations (same CMA-ES/AL), warm start from the run's best design.
Usage: comp_refine.py RUN_TAG CELL"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comp_eval as ce, comparator_atelier as ca
from atelier import Log
tag, cell = sys.argv[1], sys.argv[2]
R = os.path.expanduser("~/atelier_repro")
st = json.load(open(f"{R}/runs/{tag}/state.json"))
caps = json.load(open(f"{R}/transistor/final/{cell}/results.json"))["pex_net_caps_fF"]
el = ce.parse(st["netlist"])
xp = [e for e in el if e["nodes"][1] == "inp"][0]["nodes"][0]; xn = [e for e in el if e["nodes"][1] == "inn"][0]["nodes"][0]
# map extracted internal nets to xp/xn by value order is ambiguous -> use the larger of the two unnamed nets for both (symmetric)
unnamed = sorted([v for k, v in caps.items() if k.startswith("n")], reverse=True)
cx = (unnamed[0] if unnamed else 15.0) * 1.2e-15
co = max(caps.get("outp", 15), caps.get("outn", 15)) * 1.2e-15
ce.PARA = {"outp": co, "outn": co, xp: cx, xn: cx}
wd = f"{R}/runs/{tag}_para"; os.makedirs(wd, exist_ok=True)
log = Log(f"{R}/logs/{tag}_para.log")
log(f"parasitic-aware refinement of {tag}: extra node caps {ce.PARA}")
bounds = {}
for p in ce.placeholders(el):
    a, b = ((0.4e-6, 20e-6) if p.startswith("VAL_W") else (0.18e-6, 1e-6)); bounds[p] = [a, b]
best, evals = ca.optimize(el, bounds, st["best"]["params"], 0.15, wd, log, 7)
log.block("best", best)
json.dump(dict(best=best, para=ce.PARA, netlist=st["netlist"]), open(f"{wd}/refined.json", "w"), indent=1)
print(json.dumps(best["metrics"]))
