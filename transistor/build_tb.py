#!/usr/bin/env python
"""Testbench schematic ATELIER_REPRO_TB/TB_<CELL>: open-loop AC with DC unity feedback (1 GOhm / 1 F),
CL || RL load, ideal bias current. Real wires; labels only for VDD. Usage: build_tb.py CELL CL_pF IBIAS_A"""
import sys, subprocess, os
B = os.path.expanduser("~/virtuoso-bridge-lite/.venv/bin/virtuoso-bridge")
cell, CL, IB = sys.argv[1], sys.argv[2], sys.argv[3]
tb = f"TB_{cell}"
sk = [f'cv = dbOpenCellViewByType("ATELIER_REPRO_TB" "{tb}" "schematic" "schematic" "w")']


def inst(lib, master, name, x, y, orient="R0", props=()):
    sk.append(f'm = dbOpenCellViewByType("{lib}" "{master}" "symbol")')
    sk.append(f'i = dbCreateInst(cv m "{name}" {x}:{y} "{orient}")')
    for k, v in props:
        sk.append(f'dbCreateProp(i "{k}" "string" "{v}")')


def wire(pts, net=None, lab=None, vert=False):
    sk.append("schCreateWire(cv \"draw\" \"full\" list(" + " ".join(f"{x}:{y}" for x, y in pts) + ") 0.0625 0.0625 0.0)")
    if net:
        x, y = lab
        sk.append(f'schCreateWireLabel(cv nil {x}:{y} "{net}" "lowerCenter" "{"R90" if vert else "R0"}" "stick" 0.0625 nil)')


def gnd(x, y):
    inst("analogLib", "gnd", f"G{len(sk)}", x, y)


# DUT (pins: vinp -1.5,0.5  vinn -1.5,-0.5  vout 1.5,0  VDD 0,1  ibias -0.5,1  VSS 0,-1)
X, Y = 4.0, 2.0
inst("ATELIER_REPRO", cell, "XDUT", X, Y)
# supply
inst("analogLib", "vdc", "V0", 0.75, 3.75, props=[("vdc", "1.8")]); gnd(0.75, 3.375)
wire([(0.75, 3.75), (0.75, 4.25), (4.0, 4.25), (4.0, 3.0)], "VDD", (2.0, 4.28))
# bias current VDD -> ibias
inst("analogLib", "idc", "I0", 3.5, 3.875, props=[("idc", IB)])
wire([(3.5, 4.25), (3.5, 3.875)])
wire([(3.5, 3.5), (3.5, 3.0)], "ibias", (3.47, 3.25), vert=True)
# VSS
wire([(4.0, 1.0), (4.0, 0.5)]); gnd(4.0, 0.5)
# input source at vinp (DC 0.9 V, AC 1)
inst("analogLib", "vdc", "V1", 1.5, 2.5, props=[("vdc", "0.9"), ("acm", "1")]); gnd(1.5, 2.125)
wire([(1.5, 2.5), (2.5, 2.5)], "vinp", (2.0, 2.53))
# vinn: DC feedback resistor from vout, AC-ground capacitor
wire([(2.5, 1.5), (2.0, 1.5)], "vinn", (2.3, 1.53))
inst("analogLib", "cap", "CF", 2.0, 1.5, props=[("c", "1")]); gnd(2.0, 1.125)
inst("analogLib", "res", "RF", 3.0, 0.75, "R90", [("r", "1G")])
wire([(2.25, 1.5), (2.25, 0.75), (3.0, 0.75)])
wire([(3.375, 0.75), (5.75, 0.75), (5.75, 2.0)])
# output + load
wire([(5.5, 2.0), (6.75, 2.0)], "vout", (6.1, 2.03))
inst("analogLib", "cap", "CL", 6.25, 2.0, props=[("c", f"{CL}p")]); gnd(6.25, 1.625)
inst("analogLib", "res", "RL", 6.75, 2.0, props=[("r", "1M")]); gnd(6.75, 1.625)
sk.append(f'dbCreateLabel(cv list("text" "drawing") 0.5:4.6 "{tb}: open-loop AC with DC unity feedback (RF=1G, CF=1F), CL={CL}p, RL=1M, Ibias={IB}" "lowerLeft" "R0" "stick" 0.08)')
sk.append('r = schCheck(cv) printf("SCHCHECK %L\\n" r) dbSave(cv) dbClose(cv) r')
path = f"/tmp/claude-1001/-home-arehman/cf990e73-aba1-436f-bb00-9bc675a92e49/scratchpad/{tb}.il"
open(path, "w").write("let((cv m i r)\n" + "\n".join(sk) + "\n)\n")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import vb
sk_txt = open(path).read().replace('sk.append', '')
r = vb.run_skill(path)
print(r["done"], r["errors"], [l for l in open(r["log"], errors="ignore").read().splitlines() if "SCH-" in l][-3:])
