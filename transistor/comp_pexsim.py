#!/usr/bin/env python
"""Comparator: quantized schematic vs extracted layout on the sizing testbench, 5 corners; per-net parasitic caps.
Usage: comp_pexsim.py CELL RUN_TAG"""
import sys, os, json, re, collections
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "comparator")); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import comp_eval as ce
cell, tag = sys.argv[1], sys.argv[2]
H = os.path.dirname(os.path.abspath(__file__))
res = json.load(open(f"{H}/final/{cell}/results.json")); st = json.load(open(f"{H}/../runs/{tag}/state.json"))
el = ce.parse(st["netlist"]); Q = res["units"]
qel = [dict(e, w=f"{Q[e['name']]['wu'] * Q[e['name']]['m']:.4f}u", l=f"{Q[e['name']]['l']:.4f}u") for e in el]
pex = open(f"{H}/final/{cell}/pv/{cell}_pex.scs").read()
# per-net parasitic caps
L = pex.splitlines(); par = {}
def f(x):
    while par.get(x, x) != x: x = par[x]
    return x
for l in L:
    m = re.match(r"^\S+ \((\S+) (\S+)\) resistor", l)
    if m: par.setdefault(m.group(1), m.group(1)); par.setdefault(m.group(2), m.group(2)); par[f(m.group(1))] = f(m.group(2))
grp = collections.defaultdict(list)
for k in par: grp[f(k)].append(k)
def nn(n):
    for p in ("outp", "outn", "inp", "inn", "clk", "VDD", "VSS"):
        if any(k.startswith(p) for k in grp.get(f(n), [n])): return p
    return "n" + f(n)
tot = collections.Counter()
for l in L:
    m = re.match(r"^\S+ \((\S+) (\S+)\) capacitor c=(\S+)", l)
    if m:
        a, b = nn(m.group(1)), nn(m.group(2)); c = float(m.group(3)); tot[a] += c; tot[b] += c
caps = {k: round(v * 1e15, 2) for k, v in tot.most_common(10)}
print("parasitic C per net (fF):", caps)
wd = f"{H}/final/{cell}/sim"; out = {}
for sec in ("NN", "SS", "FF", "SF", "FS"):
    for kind in ("sch", "pex"):
        txt = ce.netlist(qel, [{}], "nom").replace("section=NN", f"section={sec}")
        if kind == "pex":
            txt = re.sub(r"subckt comp0 .*?ends comp0", pex.strip() + f"\nsubckt comp0 clk inp inn outp outn vdd vss\nXP (vdd vss clk inn inp outn outp) {cell}\nends comp0", txt, flags=re.S)
        rc, base, dt = ce.run(txt, wd, f"{kind}_{sec}")
        d = ce.read_tran(os.path.join(base + ".raw", "tr.tran.tran")); m = ce.measure_nom(d, 0)
        m["pd_fJ"] = m["power_uW"] * m["delay_ps"] * 1e-3; out[f"{kind}_{sec}"] = m
        print(kind, sec, {k: round(v, 2) for k, v in m.items()})
res["corner_sims"] = out; res["pex_net_caps_fF"] = caps
json.dump(res, open(f"{H}/final/{cell}/results.json", "w"), indent=1, default=str)
