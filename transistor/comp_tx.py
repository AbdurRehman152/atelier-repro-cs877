#!/usr/bin/env python
"""Comparator (StrongARM) transistor-level deliverables from a comparator run:
role identification -> unit-transistor quantization -> verification (same testbench as the sizing loop)
-> symmetric schematic -> symbol -> layout (pools, guard rings, dummies, mirror-symmetric routing) -> DRC/LVS.
Usage: comp_tx.py RUN_TAG CELL [stages: q sch lay]"""
import json, math, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "comparator")); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import comp_eval as ce, vb
from build_schematic import Sch, mprops
import build_layout as bl

ROOT = os.path.expanduser("~/atelier_repro")
tag, cell = sys.argv[1], sys.argv[2]
stages = sys.argv[3:] or ["q", "sch", "lay"]
st = json.load(open(os.path.join(ROOT, "runs", tag, "state.json")))
el = ce.parse(st["netlist"]); vals = st["best"]["params"]
OUT = os.path.join(HERE, "final", cell); os.makedirs(OUT, exist_ok=True)


def roles(el):
    r = {}
    for e in el:
        d, g, s_, b = e["nodes"]
        if e["typ"] == "nmos1" and g == "clk": r["tail"] = e
        elif e["typ"] == "nmos1" and g in ("inp", "inn"): r["in_" + g] = e
        elif e["typ"] == "nmos1" and g in ("outp", "outn"): r["nl_" + d] = e
        elif e["typ"] == "pmos1" and g in ("outp", "outn"): r["pl_" + d] = e
        elif e["typ"] == "pmos1" and g == "clk": r["rs_" + d] = e
    need = ["tail", "in_inp", "in_inn", "nl_outp", "nl_outn", "pl_outp", "pl_outn", "rs_outp", "rs_outn"]
    miss = [k for k in need if k not in r]
    if miss:
        raise SystemExit(f"not a StrongARM-like netlist, missing roles {miss}")
    r["xp"], r["xn"] = r["in_inp"]["nodes"][0], r["in_inn"]["nodes"][0]
    r["rs_xp"], r["rs_xn"] = r.get("rs_" + r["xp"]), r.get("rs_" + r["xn"])
    return r


R = roles(el)
# ---------------- quantization to unit transistors (one unit width per pool, input pair even multiplier)
sz = {e["name"]: ce.sizes(e, vals) for e in el}
Win = sz[R["in_inp"]["name"]][0] * 1e6
m_in = 2 if Win / 2 >= 0.6 else 1
wu_in = max(0.6, round(Win / m_in / 0.05) * 0.05)
nn = [R["tail"], R["nl_outp"], R["nl_outn"]]
pp = [R["pl_outp"], R["pl_outn"], R["rs_outp"], R["rs_outn"]] + [x for x in (R["rs_xp"], R["rs_xn"]) if x]
wu_n = max(0.6, round(min(sz[e["name"]][0] for e in nn) * 1e6 / 0.05) * 0.05)
wu_p = max(0.6, round(min(sz[e["name"]][0] for e in pp) * 1e6 / 0.05) * 0.05)
Q = {}
for e in el:
    w, l = sz[e["name"]]; w *= 1e6; l = round(l * 1e6 / 0.01) * 0.01
    if e in (R["in_inp"], R["in_inn"]):
        Q[e["name"]] = dict(typ="n", wu=wu_in, l=l, m=m_in)
    else:
        wu = wu_n if e["typ"] == "nmos1" else wu_p
        Q[e["name"]] = dict(typ="n" if e["typ"] == "nmos1" else "p", wu=wu, l=l, m=max(1, int(round(w / wu))))
# symmetric pairs must be identical
for a, b in (("in_inp", "in_inn"), ("nl_outp", "nl_outn"), ("pl_outp", "pl_outn"), ("rs_outp", "rs_outn"), ("rs_xp", "rs_xn")):
    if R.get(a) and R.get(b):
        Q[R[b]["name"]] = dict(Q[R[a]["name"]])
qvals = {}
qel = []
for e in el:
    q = Q[e["name"]]
    qel.append(dict(e, w=f"{q['wu'] * q['m']:.4f}u", l=f"{q['l']:.4f}u"))
res = json.load(open(os.path.join(OUT, "results.json"))) if os.path.exists(os.path.join(OUT, "results.json")) else {}

if "q" in stages:
    r0, _ = ce.evaluate(el, [vals], os.path.join(OUT, "sim"), "orig", nmc=40, seed=5)
    r1, _ = ce.evaluate(qel, [{}], os.path.join(OUT, "sim"), "quant", nmc=40, seed=5)
    res.update(roles={k: v["name"] for k, v in R.items() if isinstance(v, dict)}, units=Q, optimized=r0[0], quantized=r1[0])
    print("optimized:", r0[0]); print("quantized:", r1[0])

if "sch" in stages:
    s = Sch(cell)
    VDDY, VSSY = 3.75, -0.25
    P = lambda name: mprops(Q[R[name]["name"]])
    nm = lambda k: R[k]["name"]
    s.add(nm("tail"), "nmos", 3.75, 0.25, "R0", P("tail"))
    s.add(nm("in_inp"), "nmos", 3.0, 1.0, "R0", P("in_inp"))
    s.add(nm("in_inn"), "nmos", 5.0, 1.0, "MY", P("in_inn"))
    s.add(nm("nl_outn"), "nmos", 3.5, 2.0, "MY", P("nl_outn"))
    s.add(nm("nl_outp"), "nmos", 4.5, 2.0, "R0", P("nl_outp"))
    s.add(nm("pl_outn"), "pmos", 3.5, 3.0, "MY", P("pl_outn"))
    s.add(nm("pl_outp"), "pmos", 4.5, 3.0, "R0", P("pl_outp"))
    s.add(nm("rs_outn"), "pmos", 2.25, 3.0, "R0", P("rs_outn"))
    s.add(nm("rs_outp"), "pmos", 5.75, 3.0, "MY", P("rs_outp"))
    if R.get("rs_xp"):
        s.add(R["rs_xp"]["name"], "pmos", 2.25, 1.75, "R0", mprops(Q[R["rs_xp"]["name"]]))
        s.add(R["rs_xn"]["name"], "pmos", 5.75, 1.75, "MY", mprops(Q[R["rs_xn"]["name"]]))
    s.wire([(1.5, VDDY), (6.5, VDDY)], "VDD"); s.wire([(1.5, VSSY), (6.5, VSSY)], "VSS")
    for k in ("pl_outn", "pl_outp", "rs_outn", "rs_outp"):
        s.wire([(nm(k), "S"), (s.T(nm(k), "S")[0], VDDY)])
    for k in ("pl_outn", "pl_outp", "rs_outn", "rs_outp"):
        o = s.inst[nm(k)][3]; s.stub((nm(k), "B"), "VDD", (0.125, 0) if o == "R0" else (-0.125, 0))
    for k in ("tail", "in_inp", "in_inn", "nl_outn", "nl_outp"):
        o = s.inst[nm(k)][3]; s.stub((nm(k), "B"), "VSS", (0.125, 0) if o == "R0" else (-0.125, 0))
    s.wire([(nm("tail"), "S"), (4.0, VSSY)])
    # tail node
    s.wire([(nm("in_inp"), "S"), (3.25, 0.625), (4.75, 0.625), (nm("in_inn"), "S")], "tail", lab=(4.4, 0.625))
    s.wire([(nm("tail"), "D"), (4.0, 0.625)])
    # internal nodes xp / xn (input pair drain -> NMOS latch source)
    s.wire([(nm("in_inp"), "D"), (nm("nl_outn"), "S")], R["xp"], lab=(3.25, 1.35))
    s.wire([(nm("in_inn"), "D"), (nm("nl_outp"), "S")], R["xn"], lab=(4.75, 1.35))
    # output nodes
    s.wire([(nm("nl_outn"), "D"), (nm("pl_outn"), "D")], "outn", lab=(3.25, 2.7))
    s.wire([(nm("nl_outp"), "D"), (nm("pl_outp"), "D")], "outp", lab=(4.75, 2.7))
    # cross-coupled gates: left gate bus (x=3.625) = outp, right gate bus (x=4.375) = outn, crossing wires
    s.wire([(nm("pl_outn"), "G"), (3.625, 3.0), (3.625, 2.0), (nm("nl_outn"), "G")])
    s.wire([(nm("pl_outp"), "G"), (4.375, 3.0), (4.375, 2.0), (nm("nl_outp"), "G")])
    s.wire([(3.625, 2.625), (4.75, 2.625)])
    s.wire([(4.375, 2.375), (3.25, 2.375)])
    # resets
    s.wire([(nm("rs_outn"), "D"), (2.5, 2.5), (3.25, 2.5)])
    s.wire([(nm("rs_outp"), "D"), (5.5, 2.5), (4.75, 2.5)])
    for k in ("rs_outn", "rs_outp"):
        s.stub((nm(k), "G"), "clk", (-0.125, 0) if s.inst[nm(k)][3] == "R0" else (0.125, 0))
    if R.get("rs_xp"):
        a, b = R["rs_xp"]["name"], R["rs_xn"]["name"]
        s.wire([(a, "D"), (2.5, 1.5), (3.25, 1.5)]); s.wire([(b, "D"), (5.5, 1.5), (4.75, 1.5)])
        s.stub((a, "S"), "VDD", (0, 0.125)); s.stub((b, "S"), "VDD", (0, 0.125))
        s.stub((a, "B"), "VDD", (0.125, 0)); s.stub((b, "B"), "VDD", (-0.125, 0))
        s.stub((a, "G"), "clk", (-0.125, 0)); s.stub((b, "G"), "clk", (0.125, 0))
    # pins
    s.wire([(2.5, 2.5), (1.5, 2.5)], "outn", lab=(1.9, 2.5)); s.pin("outn", "opin", 1.5, 2.5, "R180")
    s.wire([(5.5, 2.5), (6.5, 2.5)], "outp", lab=(6.1, 2.5)); s.pin("outp", "opin", 6.5, 2.5, "R0")
    s.wire([(nm("in_inp"), "G"), (1.5, 1.0)], "inp", lab=(2.0, 1.0)); s.pin("inp", "ipin", 1.5, 1.0, "R0")
    s.wire([(nm("in_inn"), "G"), (6.5, 1.0)], "inn", lab=(6.0, 1.0)); s.pin("inn", "ipin", 6.5, 1.0, "R180")
    s.wire([(nm("tail"), "G"), (1.5, 0.25)], "clk", lab=(2.2, 0.25)); s.pin("clk", "ipin", 1.5, 0.25, "R0")
    s.pin("VDD", "iopin", 1.5, VDDY); s.pin("VSS", "iopin", 1.5, VSSY)
    s.note(f"{cell}: StrongARM latch comparator (Atelier comparator flow), gpdk180 1.8 V", 1.5, 4.1, 0.08)
    r, chk = s.commit()
    print("schematic", chk)
    res["schematic_check"] = chk[-1] if chk else None
    # auto-generated rectangular symbol + comparator glyph
    skl = os.path.join(vb.SCR, f"sym_{cell}.il")
    open(skl, "w").write(f'''let((pl s)
  pl = schSchemToPinList("ATELIER_REPRO" "{cell}" "schematic")
  schPinListToSymbol("ATELIER_REPRO" "{cell}" "symbol" pl)
  s = dbOpenCellViewByType("ATELIER_REPRO" "{cell}" "symbol" nil "a")
  when(s dbCreateLabel(s list("device" "drawing") centerBox(s~>bBox) "CMP" "centerCenter" "R0" "stick" 0.1) dbSave(s) dbClose(s))
  t)
''')
    print("symbol", vb.run_skill(skl)["done"])

if "tb" in stages:
    # testbench schematic ATELIER_REPRO_TB/TB_<cell>: 1 GHz clock, inputs at VCM +/- 5 mV, 5 fF loads (same as sizing TB)
    tb = f"TB_{cell}"
    sk = [f'cv = dbOpenCellViewByType("ATELIER_REPRO_TB" "{tb}" "schematic" "schematic" "w")']
    def inst(lib, master, name, x, y, orient="R0", props=()):
        sk.append(f'm = dbOpenCellViewByType("{lib}" "{master}" "symbol") i = dbCreateInst(cv m "{name}" {x}:{y} "{orient}")')
        for k, v in props:
            sk.append(f'dbCreateProp(i "{k}" "string" "{v}")')
    def wire(pts, net=None, lab=None, vert=False):
        sk.append("schCreateWire(cv \"draw\" \"full\" list(" + " ".join(f"{x}:{y}" for x, y in pts) + ") 0.0625 0.0625 0.0)")
        if net:
            sk.append(f'schCreateWireLabel(cv nil {lab[0]}:{lab[1]} "{net}" "lowerCenter" "{"R90" if vert else "R0"}" "stick" 0.0625 nil)')
    gn = [0]
    def gnd(x, y, o="R0"):
        gn[0] += 1; inst("analogLib", "gnd", f"G{gn[0]}", x, y, o)
    inst("ATELIER_REPRO", cell, "XDUT", 4.0, 2.0)
    inst("analogLib", "vdc", "V0", 3.0, 3.5, props=[("vdc", "1.8")]); gnd(3.0, 3.125)
    wire([(4.9375, 2.5), (4.9375, 3.75), (3.0, 3.75), (3.0, 3.5)], "VDD", (3.9, 3.78))
    wire([(4.8125, 2.5), (4.8125, 2.75)]); gnd(4.8125, 2.75, "R180")
    inst("analogLib", "vpulse", "VCLK", 2.0, 2.25, props=[("v1", "0"), ("v2", "1.8"), ("per", "1n"), ("pw", "480p"), ("tr", "20p"), ("tf", "20p"), ("td", "1n")])
    gnd(2.0, 1.875)
    wire([(2.0, 2.25), (3.5, 2.25), (3.5, 2.0), (4.0, 2.0)], "clk", (2.7, 2.28))
    inst("analogLib", "vdc", "VINP", 1.0, 1.25, props=[("vdc", "0.905")]); gnd(1.0, 0.875)
    wire([(1.0, 1.25), (3.75, 1.25), (3.75, 1.75), (4.0, 1.75)], "inp", (2.0, 1.28))
    inst("analogLib", "vdc", "VINN", 2.75, 1.0, props=[("vdc", "0.895")]); gnd(2.75, 0.625)
    wire([(2.75, 1.0), (2.75, 1.875), (4.0, 1.875)], "inn", (3.3, 1.905))
    wire([(5.75, 1.875), (6.5, 1.875)], "outp", (6.1, 1.905))
    inst("analogLib", "cap", "CLP", 6.5, 1.875, props=[("c", "5f")]); gnd(6.5, 1.5)
    wire([(5.75, 2.0), (7.0, 2.0)], "outn", (6.4, 2.03))
    inst("analogLib", "cap", "CLN", 7.0, 2.0, props=[("c", "5f")]); gnd(7.0, 1.625)
    sk.append(f'dbCreateLabel(cv list("text" "drawing") 1.0:4.1 "{tb}: CLK 1 GHz, VCM 0.9 V +/- 5 mV, 5 fF loads (same as the sizing testbench)" "lowerLeft" "R0" "stick" 0.08)')
    sk.append('r = schCheck(cv) printf("SCHCHECK %L\\n" r) dbSave(cv) dbClose(cv) r')
    path = os.path.join(vb.SCR, f"{tb}.il"); open(path, "w").write("let((cv m i r)\n" + "\n".join(sk) + "\n)\n")
    rr = vb.run_skill(path)
    print("tb", [l for l in open(rr["log"], errors="ignore").read().splitlines() if "SCHCHECK" in l or "Error" in l][-2:])

if "lay" in stages:
    ly = bl.LY()
    def U(key, g, s_, d, flip=False):
        e = R[key]; q = Q[e["name"]]
        up = lambda n: {"vdd": "VDD", "vss": "VSS"}.get(n, n)
        return [dict(dev=e["name"], g=up(g), s=up(s_), d=up(d), L=q["l"], W=q["wu"], flip=flip) for _ in range(q["m"])]
    # NMOS pool: input pair ABBA (or AB), NMOS latch pair, tail
    ip = U("in_inp", "inp", "tail", R["xp"]); im = U("in_inn", "inn", "tail", R["xn"])
    if len(ip) == 2:
        row_in = [ip[0], im[0], im[1], ip[1]]
    else:
        row_in = ip + im
    for k, u in enumerate(row_in):
        u["flip"] = k < len(row_in) / 2
    row_nl = U("nl_outn", "outp", R["xp"], "outn", True) + U("nl_outp", "outn", R["xn"], "outp", False)
    row_t = U("tail", "clk", "vss", "tail")
    Wn = Q[R["tail"]["name"]]["wu"]
    # one pool per unit width: input pair has its own unit width
    pin_ = bl.Pool("INPAIR", "n", wu_in, [row_in], "VSS")
    nsea = bl.Pool("NSEA", "n", Wn, [row_nl, row_t], "VSS")
    rows_p = [U("pl_outn", "outp", "vdd", "outn", True) + U("pl_outp", "outn", "vdd", "outp", False),
              U("rs_outn", "clk", "vdd", "outn", True) + U("rs_outp", "clk", "vdd", "outp", False)]
    if R.get("rs_xp"):
        rows_p.append(U("rs_xp", "clk", "vdd", R["xp"], True) + U("rs_xn", "clk", "vdd", R["xn"], False))
    psea = bl.Pool("PSEA", "p", wu_p, rows_p, "VDD")
    pools = [nsea, pin_, psea] if False else [pin_, nsea, psea]
    r, info = bl.finish(ly, pools, {}, cell, LEFT=("inp", "outn", R["xp"]), order_l=("inp", R["xp"], "outn"),
                        order_r=("inn", R["xn"], "outp"), pins=("inp", "inn", "outp", "outn", "clk", "VDD", "VSS"),
                        always=("outp", "outn", R["xp"], R["xn"]), caps=(), refpath=os.path.join(OUT, "x"),
                        trunk_x={R["xp"]: [-1.0], R["xn"]: [1.0], "outn": [-2.0], "outp": [2.0], "inp": [-3.0], "inn": [3.0],
                                 "tail": [0.0], "clk": [-4.0, 4.0], "VDD": [-5.0, 5.0], "VSS": [-6.0, 6.0]},
                        pairs=[(R["xp"], R["xn"])])
    print("layout", r["done"], r["errors"][:3])
json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1, default=str)
