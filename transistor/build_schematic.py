#!/usr/bin/env python
"""Build the transistor-level NMCF opamp schematic in Virtuoso (lib ATELIER_REPRO) from refined.json.
Real wires between terminals, labels on wires (vertical text on vertical wires), pins at the sheet edges,
VDD/VSS rails, supply/bias stubs only for bulks and long bias nets. Usage: build_schematic.py refined.json CELL"""
import json, sys, os, subprocess
LIB = "ATELIER_REPRO"
B = os.path.expanduser("~/virtuoso-bridge-lite/.venv/bin/virtuoso-bridge")
G = 0.0625
# terminal offsets for R0 (gpdk180 symbols)
TN = {"G": (0, 0), "D": (0.25, 0.1875), "S": (0.25, -0.1875), "B": (0.25, 0)}
TP = {"G": (0, 0), "S": (0.25, 0.1875), "D": (0.25, -0.1875), "B": (0.25, 0)}
TC = {"PLUS": (0, 0), "MINUS": (0, -0.375)}


def rot(p, o):
    x, y = p
    return {"R0": (x, y), "MY": (-x, y), "R90": (-y, x), "R270": (y, -x), "MX": (x, -y), "R180": (-x, -y)}[o]


class Sch:
    def __init__(s, cell):
        s.cell = cell; s.sk = []; s.inst = {}
        s.sk.append(f'cv = dbOpenCellViewByType("{LIB}" "{cell}" "schematic" "schematic" "w")')
        s.sk.append('ipin = dbOpenCellViewByType("basic" "ipin" "symbol") opin = dbOpenCellViewByType("basic" "opin" "symbol") iopin = dbOpenCellViewByType("basic" "iopin" "symbol")')

    def add(s, name, master, x, y, orient="R0", props=None):
        tab = {"nmos": TN, "pmos": TP, "mimcap": TC}[master]
        s.inst[name] = (master, x, y, orient, tab)
        s.sk.append(f'm = dbOpenCellViewByType("gpdk180" "{master}" "symbol")')
        s.sk.append(f'i = dbCreateInst(cv m "{name}" {x}:{y} "{orient}")')
        for k, v in (props or {}).items():
            s.sk.append(f'dbCreateProp(i "{k}" "string" "{v}")')

    def T(s, name, term):
        master, x, y, o, tab = s.inst[name]
        dx, dy = rot(tab[term], o)
        return (round(x + dx, 5), round(y + dy, 5))

    def P(s, r):
        return s.T(*r) if isinstance(r[0], str) else r

    def wire(s, pts, net=None, lab=None):
        pts = [s.P(p) for p in pts]
        s.sk.append("schCreateWire(cv \"draw\" \"full\" list(" + " ".join(f"{x}:{y}" for x, y in pts) + ") 0.0625 0.0625 0.0)")
        if net:
            # label on the longest segment, centred, text along the wire
            segs = list(zip(pts[:-1], pts[1:]))
            (a, b) = max(segs, key=lambda ab: abs(ab[0][0] - ab[1][0]) + abs(ab[0][1] - ab[1][1]))
            if lab:
                mx, my = lab
            else:
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            vert = abs(a[0] - b[0]) < 1e-9
            if vert:
                s.sk.append(f'schCreateWireLabel(cv nil {mx - 0.03125}:{my} "{net}" "lowerCenter" "R90" "stick" 0.0625 nil)')
            else:
                s.sk.append(f'schCreateWireLabel(cv nil {mx}:{my + 0.03125} "{net}" "lowerCenter" "R0" "stick" 0.0625 nil)')

    def stub(s, ref, net, d=(0, 0.125), just="lowerCenter"):
        a = s.P(ref); b = (round(a[0] + d[0], 5), round(a[1] + d[1], 5))
        s.sk.append(f"schCreateWire(cv \"draw\" \"full\" list({a[0]}:{a[1]} {b[0]}:{b[1]}) 0.0625 0.0625 0.0)")
        if d[0] == 0:
            jy = b[1] + (0.02 if d[1] > 0 else -0.02)
            s.sk.append(f'schCreateWireLabel(cv nil {b[0]}:{jy} "{net}" "{"lowerCenter" if d[1] > 0 else "upperCenter"}" "R0" "stick" 0.05 nil)')
        else:
            jx = b[0] + (0.02 if d[0] > 0 else -0.02)
            s.sk.append(f'schCreateWireLabel(cv nil {jx}:{b[1]} "{net}" "{"centerLeft" if d[0] > 0 else "centerRight"}" "R0" "stick" 0.05 nil)')

    def pin(s, name, kind, x, y, orient="R0"):
        s.sk.append(f'schCreatePin(cv {kind} "{name}" "{ {"ipin":"input","opin":"output","iopin":"inputOutput"}[kind] }" nil {x}:{y} "{orient}")')

    def note(s, txt, x, y, h=0.0625):
        s.sk.append(f'dbCreateLabel(cv list("text" "drawing") {x}:{y} "{txt}" "lowerLeft" "R0" "stick" {h})')

    def commit(s):
        s.sk.append('chk = schCheck(cv) printf("SCHCHECK %L\\n" chk) dbSave(cv) dbClose(cv) t')
        path = f"/tmp/claude-1001/-home-arehman/cf990e73-aba1-436f-bb00-9bc675a92e49/scratchpad/sch_{s.cell}.il"
        open(path, "w").write("let((cv ipin opin iopin m i chk)\n" + "\n".join(s.sk) + "\n)\n")
        import vb
        r = vb.run_skill(path)
        txt = open(r["log"], errors="ignore").read()
        return r, [l for l in txt.splitlines() if "SCHCHECK" in l or "SCH-" in l]


def mprops(d):
    w = d["wu"]; l = d["l"]
    w = round(w, 4); l = round(l, 4)
    return {"w": f"{w:g}u", "fw": f"{w:g}u", "l": f"{l:g}u", "m": str(d["m"]), "fingers": "1",
            "ad": f"{w*0.6:.4g}p", "as": f"{w*0.6:.4g}p", "pd": f"{2*(w+0.6):.4g}u", "ps": f"{2*(w+0.6):.4g}u"}


def mim_side(c):
    """gpdk180 mimcap: C = 1 fF/um^2 * s^2 + 0.1 fF/um * 4 s  -> solve for the square side s (um)."""
    import math
    cf = c / 1e-15
    return round((-0.4 + math.sqrt(0.16 + 4 * cf)) / 2 / 0.05) * 0.05


def mim_props(c):
    side = mim_side(c)
    return {"w": f"{side:g}u", "l": f"{side:g}u", "c": f"{c*1e12:.4g}p"}


def build(refined, cell):
    dev = refined["devices"]; pas = refined["passives"]
    s = Sch(cell)
    VDDY, VSSY = 4.25, 0.5
    PROW, IROW, NROW = 3.5, 2.5, 1.0
    # ---------------- bias
    s.add("MB2", "pmos", 0.5, PROW, "R0", mprops(dev["MB2"]))
    s.add("MB1", "nmos", 1.0, NROW, "MY", mprops(dev["MB1"]))
    s.add("MB0", "nmos", 1.5, NROW, "R0", mprops(dev["MB0"]))
    # ---------------- stage 1
    s.add("M0", "pmos", 3.0, PROW, "R0", mprops(dev["M0"]))
    s.add("M1", "pmos", 2.5, IROW, "R0", mprops(dev["M1"]))
    s.add("M2", "pmos", 4.0, IROW, "MY", mprops(dev["M2"]))
    s.add("M3", "nmos", 3.0, NROW, "MY", mprops(dev["M3"]))
    s.add("M4", "nmos", 3.5, NROW, "R0", mprops(dev["M4"]))
    # ---------------- stage 2
    s.add("M5", "nmos", 5.0, NROW, "R0", mprops(dev["M5"]))
    s.add("M6", "pmos", 5.5, PROW, "MY", mprops(dev["M6"]))
    s.add("M7", "pmos", 6.0, PROW, "R0", mprops(dev["M7"]))
    s.add("M8", "nmos", 6.5, NROW, "MY", mprops(dev["M8"]))
    ms = pas.get("MS")
    DX = (0.75 * ms["nser"] + 0.75) if ms else 0.0
    X = lambda v: round(v + DX, 5)
    # ---------------- output (push-pull)
    s.add("M9", "pmos", X(7.25), PROW, "R0", mprops(dev["M9"]))
    s.add("M10", "nmos", X(7.25), NROW, "R0", mprops(dev["M10"]))
    extra = "M11" if "M11" in dev else ("M12" if "M12" in dev else None)
    if extra == "M11":
        s.add("M11", "nmos", X(8.5), NROW, "MY", mprops(dev["M11"]))
    elif extra == "M12":
        s.add("M12", "pmos", X(8.5), PROW, "MY", mprops(dev["M12"]))
    # ---------------- rails
    pass
    s.wire([(0.25, VDDY), (X(8.875), VDDY)], "VDD")
    s.wire([(0.25, VSSY), (X(8.875), VSSY)], "VSS")
    for n in ("MB2", "M0", "M6", "M7", "M9") + (("M12",) if extra == "M12" else ()):
        s.wire([(n, "S"), (s.T(n, "S")[0], VDDY)])
        s.stub((n, "B"), "VDD", (0.125, 0) if s.inst[n][3] == "R0" else (-0.125, 0))
    for n in ("MB1", "MB0", "M3", "M4", "M5", "M8", "M10") + (("M11",) if extra == "M11" else ()):
        s.wire([(n, "S"), (s.T(n, "S")[0], VSSY)])
        s.stub((n, "B"), "VSS", (0.125, 0) if s.inst[n][3] == "R0" else (-0.125, 0))
    for n in ("M1", "M2"):
        s.stub((n, "B"), "VDD", (0.125, 0) if s.inst[n][3] == "R0" else (-0.125, 0))
    # ---------------- bias wiring
    s.wire([("MB1", "D"), (0.75, 3.0)], "vbp", lab=(0.75, 2.0))
    s.wire([(0.75, 3.0), ("MB2", "D")])
    s.wire([("MB2", "G"), (0.375, PROW), (0.375, 3.125), (0.75, 3.125)])     # PMOS diode (T on vbp)
    s.wire([("MB1", "G"), ("MB0", "G")], "ibias")
    s.wire([("MB0", "D"), (1.75, 1.375), (1.25, 1.375), (1.25, NROW)])   # NMOS diode
    s.wire([(1.75, 1.375), (1.75, 2.0)])
    s.pin("ibias", "ipin", 1.75, 2.0, "R270")
    s.wire([(0.75, 3.0), (2.875, 3.0), (2.875, PROW), ("M0", "G")], "vbp", lab=(1.8, 3.0))   # vbp to the tail gate
    # ---------------- stage 1 wiring
    s.wire([("M0", "D"), (3.25, 2.875)], "tail")
    s.wire([(2.75, 2.875), (3.75, 2.875)])
    s.wire([("M1", "S"), (2.75, 2.875)]); s.wire([("M2", "S"), (3.75, 2.875)])
    s.wire([("M1", "D"), ("M3", "D")], "x1")
    s.wire([("M3", "G"), ("M4", "G")])
    s.wire([(3.25, NROW), (3.25, 1.5), (2.75, 1.5)])
    s.wire([("M4", "D"), ("M2", "D")], "v1", lab=(3.75, 2.05))
    s.wire([("M1", "G"), (2.0, IROW)]); s.pin("vinn", "ipin", 2.0, IROW, "R0")
    s.wire([("M2", "G"), (4.375, IROW)]); s.pin("vinp", "ipin", 4.375, IROW, "R180")
    # ---------------- v1 distribution: M5 gate, M10 gate
    s.wire([(3.75, 1.75), (X(7.0), 1.75)], "v1", lab=(4.4, 1.75))
    s.wire([(4.75, 1.75), (4.75, NROW), ("M5", "G")])
    s.wire([(X(7.0), 1.75), (X(7.0), NROW), ("M10", "G")])
    # ---------------- stage 2 wiring
    s.wire([("M5", "D"), ("M6", "D")], "x2", lab=(5.25, 2.5))
    s.wire([("M6", "G"), ("M7", "G")])
    s.wire([(5.75, PROW), (5.75, 3.0), (5.25, 3.0)])
    s.wire([("M7", "D"), ("M8", "D")], "v2", lab=(6.25, 2.6))
    s.stub(("M8", "G"), "ibias", (0.125, 0))
    # ---------------- output stage
    s.wire([(6.25, 3.0), (X(7.0), 3.0), (X(7.0), PROW), ("M9", "G")])
    s.wire([("M9", "D"), ("M10", "D")], "vout", lab=(X(7.5), 2.75))
    s.wire([(X(7.5), 2.25), (X(9.25), 2.25)], "vout", lab=(X(8.9), 2.25))
    s.pin("vout", "opin", X(9.25), 2.25, "R0")
    if extra == "M11":
        s.wire([("M11", "D"), (X(8.25), 2.25)])
        s.stub(("M11", "G"), "ibias", (0.125, 0))
    elif extra == "M12":
        s.wire([("M12", "D"), (X(8.25), 2.25)])
        s.stub(("M12", "G"), "vbp", (0.125, 0))
    # ---------------- C2 (optionally with triode resistor chain MS) between v2 and vout at y = 2.0
    if pas.get("C2", 0) > 0:
        prev = (6.25, 2.0); x = 6.625
        if ms:
            for k in range(ms["nser"]):
                nm = f"MS{k}"
                s.add(nm, "nmos", x + 0.1875, 2.25, "R270", mprops(dict(wu=ms["wu"], l=ms["l"], m=1)))
                s.wire([prev, (nm, "S")])
                s.stub((nm, "G"), "VDD", (0, 0.125))
                s.stub((nm, "B"), "VSS", (0, -0.125))
                prev = s.T(nm, "D"); x += 0.75
        s.add("C2", "mimcap", x, 2.0, "R90", mim_props(pas["C2"]))
        s.wire([prev, ("C2", "PLUS")], "xs" if ms else None)
        s.wire([("C2", "MINUS"), (X(7.5), 2.0)])
    # ---------------- Miller RC (v1 -> MR chain -> C1 -> vout) below the VSS rail
    CY = 0.0
    s.wire([(4.5, 1.75), (4.5, CY)], None)
    mr = pas.get("MR")
    x = 4.875; prev = (4.5, CY)
    if mr:
        for k in range(mr["nser"]):
            nm = f"MR{k}"
            s.add(nm, "nmos", x, CY + 0.25, "R270", mprops(dict(wu=mr["wu"], l=mr["l"], m=1)))
            s.wire([prev, (nm, "S")])
            s.stub((nm, "G"), "VDD", (0, 0.125))
            s.stub((nm, "B"), "VSS", (0, -0.125))
            prev = s.T(nm, "D"); x += 0.75
    s.add("C1", "mimcap", x, CY, "R90", mim_props(pas["C1"]))
    s.wire([prev, ("C1", "PLUS")], "xr" if mr else None)
    s.wire([("C1", "MINUS"), (X(9.0), CY), (X(9.0), 2.25)])
    s.pin("VDD", "iopin", 0.25, VDDY, "R0"); s.pin("VSS", "iopin", 0.25, VSSY, "R0")
    topo = "NMCF + " + ("RC(v1,vout)" if mr else "C(v1,vout)") + (" + RC(v2,vout)" if ms else (" + C(v2,vout)" if pas.get("C2") else ""))
    s.note(f"{cell}: Atelier-designed {topo} opamp (behavioral -> gm/Id mapping -> corner- and parasitic-aware sizing), gpdk180 1.8 V", 0.25, 4.6, 0.09)
    return s.commit()


if __name__ == "__main__":
    ref = json.load(open(sys.argv[1]))
    print(build(ref, sys.argv[2]))
