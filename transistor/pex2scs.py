#!/usr/bin/env python
"""Convert the Quantus HSPICE extracted netlist to a Spectre subckt for gpdk180:
MOS cards -> nmos1/pmos1 with junction geometry (CDF rule ad=as=W*0.6u, pd=ps=2(W+0.6u)),
parasitic R/C kept, MIM device caps (value 0 in the extraction) set from the drawn MIM size.
Usage: pex2scs.py in.pex out.scs layout_info.json refined.json"""
import json, math, re, sys
src, dst, info_p, ref_p = sys.argv[1:5]
info = json.load(open(info_p)); ref = json.load(open(ref_p))
side = {c: s for c, s in info["caps"]}
cval = {c: (s * s * 1e-15 + 4 * s * 0.1e-15) for c, s in side.items()}
pas = ref["passives"]
raw = open(src).read().splitlines()
lines = []
for ln in raw:
    if ln.startswith("+") and lines:
        lines[-1] += " " + ln[1:]
    else:
        lines.append(ln)
nn = lambda n: re.sub(r"[^A-Za-z0-9_]", "_", n).replace("_h", "_h")
out, mos, caps = [], [], []
for ln in lines:
    t = ln.split()
    if not t or ln.startswith("*"):
        continue
    if t[0].upper() == ".SUBCKT":
        out.append("subckt " + " ".join(t[1:]))
    elif t[0].upper() == ".ENDS":
        end = "ends " + t[1]
    elif t[0][0] in "Mm":
        d, g, s_, b, model = t[1:6]
        kv = dict(x.split("=") for x in t[6:] if "=" in x)
        W, L = float(kv["W"]), float(kv["L"])
        mos.append((nn(d), nn(g), nn(s_), nn(b), model, L))
        out.append(f"{nn(t[0])} ({nn(d)} {nn(g)} {nn(s_)} {nn(b)}) {model}1 w={W:.4e} l={L:.4e} "
                   f"ad={W*0.6e-6:.3e} as={W*0.6e-6:.3e} pd={2*(W+0.6e-6):.3e} ps={2*(W+0.6e-6):.3e}")
    elif t[0][0] in "Rr":
        out.append(f"{nn(t[0])} ({nn(t[1])} {nn(t[2])}) resistor r={float(t[3]):.6g}")
    elif t[0][0] in "Cc":
        v = float(t[3])
        if v == 0.0:
            caps.append((nn(t[0]), nn(t[1]), nn(t[2])))
        else:
            out.append(f"{nn(t[0])} ({nn(t[1])} {nn(t[2])}) capacitor c={v:.6g}")
# MIM identification: the non-vout plate connects (through Quantus sub-nodes) to a triode-R chain;
# match the chain unit length to MR (C1) or MS (C2)
base = lambda n: n.split("_")[0]
Lmr = pas.get("MR", {}) and pas["MR"]["l"] * 1e-6
Lms = pas.get("MS", {}) and pas["MS"]["l"] * 1e-6
for name, a, b in caps:
    plate = a if not a.startswith("vout") else b
    Ls = [m[5] for m in mos if base(plate) in (base(m[0]), base(m[2]))]
    which = "C1"
    if Ls and Lms and Lmr:
        which = "C1" if min(abs(l - Lmr) for l in Ls) <= min(abs(l - Lms) for l in Ls) else "C2"
    out.append(f"{name} ({a} {b}) capacitor c={cval[which]:.5e}   // MIM {which}, drawn {side[which]:g} um square")
    print(name, "->", which, cval[which])
out.append(end)
open(dst, "w").write("\n".join(out) + "\n")
print("devices", len(mos), "lines", len(out))
