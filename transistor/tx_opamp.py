"""Transistor-level NMCF(+RC) opamp in gpdk180: gm/Id mapping from a behavioral design, Spectre testbench,
metrics (gain, GBW, PM, power, systematic + MC offset, noise @1 kHz, area).

Architecture (1.8 V):
  S1  : PMOS input pair M1/M2 (tail M0) + NMOS mirror load M3(diode)/M4 -> v1 (single ended)
  S2  : NMOS CS M5 (gate v1) -> PMOS diode M6 -> PMOS mirror M7 -> v2 ; NMOS current-source load M8 (non-inverting)
  S3  : PMOS CS M9 (gate v2) -> vout
  FF  : NMOS CS M10 (gate v1) -> vout (push-pull with M9); optional NMOS sink M11 for the current difference
  Comp: C1 (MIM) in series with triode NMOS resistor MR (gate VDD) between v1 and vout; C2 (MIM) between v2 and vout
  Bias: ibias (sink into MB0 NMOS diode) -> vbn ; MB1 (NMOS) -> MB2 PMOS diode -> vbp -> tail M0
All lengths/widths are expressed as unit transistors (unit W x multiplier) for layout matching.
"""
import os, re, math, json, subprocess, sys, time
import numpy as np
sys.path.insert(0, os.path.expanduser("~/atelier_repro/scripts"))
from behav import spectre_slot

MODELS = os.environ["GPDK180_MODELS"]
GMID = os.path.expanduser("~/Cadence_Work/ATELIER_REPRO_work/gmid/gmid_tables.npy")
VDD = 1.8
LS = [0.18, 0.3, 0.5, 0.8, 1.0, 1.5, 2.0, 3.0, 4.0]


class Table:
    def __init__(self):
        self.t = np.load(GMID, allow_pickle=True).item()

    def at(self, typ, L, gmid=15.0):
        """returns (A=gm/gds, Id/W [A/m], fT) at the gm/Id target, interpolating in L."""
        rows = []
        for l in LS:
            d = self.t[typ][l]
            gm = np.abs(d["M0:gm"]); i = np.abs(d["M0:ids"]); gds = np.abs(d["M0:gds"]); cgg = np.abs(d["M0:cgg"])
            j = np.argmin(np.abs(gm / i - gmid))
            rows.append((l, gm[j] / gds[j], i[j] / 10e-6, gm[j] / (2 * np.pi * cgg[j])))
        rows = np.array(rows)
        return tuple(np.interp(L, rows[:, 0], rows[:, k]) for k in (1, 2, 3))

    def L_for_A(self, typ, A, gmid=15.0):
        Ls = np.linspace(0.18, 4.0, 383)
        As = np.array([self.at(typ, l, gmid)[0] for l in Ls])
        j = np.argmin(np.abs(As - A))
        return float(Ls[j])


def snap(x, g=0.01):
    return round(x / g) * g


def comp_paths(netlist, p):
    """Read compensation paths and stage parameters from the behavioral netlist (placeholder names vary)."""
    import behav
    el = behav.parse_netlist(netlist)
    val = lambda e: behav.eval_expr(e["expr"], p)
    st = behav.stage_info(el)
    g = {}
    for x in st:
        key = {("vin", "v1"): 1, ("v1", "v2"): 2, ("v2", "vout"): 3, ("v1", "vout"): 4}.get((x["inp"], x["out"]))
        if key and key not in g:
            g[key] = behav.eval_expr(x["expr"], p)
            ro = [e for e in el if e["type"] == "resistor" and x["out"] in e["nodes"] and "0" in e["nodes"] and "VAL_A" in e["expr"]
                  and any(v in e["expr"] for v in behav.VAL_RE.findall(x["expr"]))]
            g[f"A{key}"] = val(ro[0]) * g[key] if ro else 50.0
    # passive paths
    caps = [e for e in el if e["type"] == "capacitor" and "COUT" not in e["expr"] and "CIN" not in e["expr"]]
    ress = [e for e in el if e["type"] == "resistor" and "VAL_A" not in e["expr"].split("/")[0]]
    paths = {}
    for c in caps:
        a, b = c["nodes"]
        xn = [n for n in (a, b) if n.startswith("x")]
        R = 0.0
        if xn:
            r = [e for e in ress if xn[0] in e["nodes"]][0]
            other = [n for n in r["nodes"] if n != xn[0]][0]
            a, b = other, [n for n in c["nodes"] if n != xn[0]][0]
            R = val(r)
        key = "".join(sorted((a, b), key=lambda n: ["v1", "v2", "vout", "0"].index(n) if n in ("v1", "v2", "vout", "0") else 9))
        paths[key] = (val(c), R)
    return g, paths


def map_behavioral(p, CL_pF, gmid=15.0, netlist=None):
    """Behavioral design -> physical parameters -> unit-transistor devices (see build)."""
    T = Table()
    g, paths = comp_paths(netlist, p)
    A1, A2, A3 = g["A1"], g["A2"], g["A3"]
    c1, r1 = paths.get("v1vout", (0.0, 0.0)); c2, r2 = paths.get("v2vout", (0.0, 0.0)); c3, r3 = paths.get("v20", (0.0, 0.0))
    phys = dict(I1=g[1] / gmid, I5=g[2] / gmid, I9=g[3] / gmid, I10=g.get(4, 0.1 * g[3]) / gmid,
                L1=max(0.18, T.L_for_A("p", 2 * A1)), L3=max(0.18, T.L_for_A("n", 2 * A1)),
                L7=max(0.18, T.L_for_A("p", 2 * A2)), Lbn=max(0.5, T.L_for_A("n", 2 * A2)),
                L9=max(0.18, T.L_for_A("p", 2 * A3)), gmid_in=gmid,
                C1=c1, C2=c2, R1=r1, R2=r2, C3=c3, R3=r3)
    return build(phys, T), phys


def build(ph, T=None, gmid=15.0):
    """Physical parameters -> unit-transistor device list (see map_behavioral)."""
    T = T or Table()
    I1, I5, I9, I10 = ph["I1"], ph["I5"], ph["I9"], ph["I10"]
    L1, L3, L7, Lbn, L9 = (snap(ph[k]) for k in ("L1", "L3", "L7", "Lbn", "L9"))
    Iref = min(2 * I1, 2e-6)
    Lbp = 1.0
    jn = lambda L, g=gmid: T.at("n", L, g)[1] * 1e-6      # A/um
    jp = lambda L, g=gmid: T.at("p", L, g)[1] * 1e-6
    W = {}
    W["M1"] = W["M2"] = (I1 / jp(L1, ph.get("gmid_in", gmid)), "p", L1)
    W["M3"] = W["M4"] = (I1 / jn(L3), "n", L3)
    W["M5"] = (W["M3"][0] * I5 / I1, "n", L3)
    W["M10"] = (W["M3"][0] * I10 / I1, "n", L3)
    W["M6"] = W["M7"] = (I5 / jp(L7), "p", L7)
    W["M9"] = (I9 / jp(L9), "p", L9)
    wbn = Iref / jn(Lbn, 10.0)
    W["MB0"] = W["MB1"] = (wbn, "n", Lbn)
    W["M8"] = (wbn * I5 / Iref, "n", Lbn)
    wbp = Iref / jp(Lbp, 10.0)
    W["MB2"] = (wbp, "p", Lbp)
    W["M0"] = (wbp * 2 * I1 / Iref, "p", Lbp)
    Inet = I9 - I10
    if Inet > 0.05 * max(I9, I10):
        W["M11"] = (wbn * Inet / Iref, "n", Lbn)          # NMOS sink at vout
    elif Inet < -0.05 * max(I9, I10):
        W["M12"] = (wbp * (-Inet) / Iref, "p", Lbp)       # PMOS source at vout
    dev = {}
    for t in ("n", "p"):
        ws = [w for w, tt, _ in W.values() if tt == t]
        wu = min(2.0, max(1.0, snap(min(ws), 0.05)))   # >= 1 um: contacted S/D (rule 6C)
        for k, (w, tt, L) in W.items():
            if tt == t:
                dev[k] = dict(typ=t, wu=wu, l=L, m=max(1, int(round(w / wu))))
    # input pair = own pool with its own unit width: even multiplier <= 8 (ABBA common centroid rows)
    wt = W["M1"][0]
    wu_in = max(1.0, math.ceil(wt / 8 / 0.5) * 0.5)
    m_in = max(2, 2 * int(round(wt / wu_in / 2)))
    for k in ("M1", "M2"):
        dev[k] = dict(typ="p", wu=wu_in, l=L1, m=m_in)
    pas = dict(C1=ph["C1"], C2=ph.get("C2", 0.0), Iref=Iref, R1=ph.get("R1", 0.0), R2=ph.get("R2", 0.0))
    pas["MR"] = triode_R(pas["R1"])
    pas["MS"] = triode_R(pas["R2"])
    return dev, pas


def mos_line(name, d, nodes):
    typ = "nmos1" if d["typ"] == "n" else "pmos1"
    w = d["wu"] * 1e-6; l = d["l"] * 1e-6
    return (f"{name} ({' '.join(nodes)}) {typ} w={w:.4e} l={l:.4e} m={d['m']} "
            f"ad={w*0.6e-6:.3e} as={w*0.6e-6:.3e} pd={2*(w+0.6e-6):.3e} ps={2*(w+0.6e-6):.3e}")


def triode_R(R):
    """NMOS (gate VDD) triode resistor: W = 0.6 um units in series (<= 12 um long each).
    R ~ L/(W*uCox*Vov) with uCox ~ 300 uA/V^2, Vov ~ 0.7 V (source near v1 ~ 0.6 V)."""
    if R <= 0:
        return None
    W = 0.6
    L = W * R * 300e-6 * 0.7
    nser = max(1, math.ceil(L / 12.0))
    return dict(typ="n", wu=W, l=snap(L / nser, 0.01), m=1, nser=nser)


def subckt(dev, pas, name="opamp"):
    L = [f"subckt {name} vinp vinn vout vdd vss ibias"]
    D = dev
    L.append(mos_line("M0", D["M0"], ["tail", "vbp", "vdd", "vdd"]))
    L.append(mos_line("M1", D["M1"], ["x1", "vinn", "tail", "vdd"]))      # diode side
    L.append(mos_line("M2", D["M2"], ["v1", "vinp", "tail", "vdd"]))
    L.append(mos_line("M3", D["M3"], ["x1", "x1", "vss", "vss"]))
    L.append(mos_line("M4", D["M4"], ["v1", "x1", "vss", "vss"]))
    L.append(mos_line("M5", D["M5"], ["x2", "v1", "vss", "vss"]))
    L.append(mos_line("M6", D["M6"], ["x2", "x2", "vdd", "vdd"]))
    L.append(mos_line("M7", D["M7"], ["v2", "x2", "vdd", "vdd"]))
    L.append(mos_line("M8", D["M8"], ["v2", "ibias", "vss", "vss"]))
    L.append(mos_line("M9", D["M9"], ["vout", "v2", "vdd", "vdd"]))
    L.append(mos_line("M10", D["M10"], ["vout", "v1", "vss", "vss"]))
    if "M11" in D:
        L.append(mos_line("M11", D["M11"], ["vout", "ibias", "vss", "vss"]))
    if "M12" in D:
        L.append(mos_line("M12", D["M12"], ["vout", "vbp", "vdd", "vdd"]))
    L.append(mos_line("MB0", D["MB0"], ["ibias", "ibias", "vss", "vss"]))
    L.append(mos_line("MB1", D["MB1"], ["vbp", "ibias", "vss", "vss"]))
    L.append(mos_line("MB2", D["MB2"], ["vbp", "vbp", "vdd", "vdd"]))
    L.append(f"C1 (xr vout) capacitor c={pas['C1']:.4e}")
    if pas.get("MR"):
        r = pas["MR"]; prev = "v1"
        for k in range(r["nser"]):
            nxt = "xr" if k == r["nser"] - 1 else f"xr{k}"
            L.append(mos_line(f"MR{k}", r, [prev, "vdd", nxt, "vss"]))
            prev = nxt
    else:
        L.append("RS (v1 xr) resistor r=1")
    if pas.get("C2", 0) > 0:
        if pas.get("MS"):
            r = pas["MS"]; prev = "v2"
            for k in range(r["nser"]):
                nxt = "xs" if k == r["nser"] - 1 else f"xs{k}"
                L.append(mos_line(f"MS{k}", r, [prev, "vdd", nxt, "vss"]))
                prev = nxt
            L.append(f"C2 (xs vout) capacitor c={pas['C2']:.4e}")
        else:
            L.append(f"C2 (v2 vout) capacitor c={pas['C2']:.4e}")
    # optional layout-parasitic estimates (node -> C to ground), used for parasitic-aware sizing
    for k, (node, c) in enumerate(sorted(pas.get("par", {}).items())):
        L.append(f"CPAR{k} ({node} vss) capacitor c={c:.3e}")
    L.append(f"ends {name}")
    return L


def area_um2(dev, pas):
    a = sum(d["wu"] * d["l"] * d["m"] for d in dev.values())
    for k in ("MR", "MS"):
        if pas.get(k):
            r = pas[k]; a += r["wu"] * r["l"] * r["nser"]
    return a


def testbench(sub, CL_pF, ibias, mode="ac", extra=""):
    L = ["simulator lang=spectre", "global 0", f'include "{MODELS}" section=' + ("stat" if mode == "mc" else "NN")]
    L += sub
    L += ["VDD (vdd 0) vsource dc=1.8", "VSS (vss 0) vsource dc=0", f"IB (vdd ib) isource dc={ibias}",
          "VIN (vinp 0) vsource dc=0.9 mag=1",
          "RF (vout vinn) resistor r=1e9", "CF (vinn 0) capacitor c=1",          # DC unity feedback, AC open loop
          "XO (vinp vinn vout vdd vss ib) opamp", f"CL (vout 0) capacitor c={CL_pF}p", "RL (vout 0) resistor r=1e6"]
    if mode == "ac":
        L += ["save vout vinn VDD:p XO.v1 XO.v2",
              "op1 dc", "ac1 ac start=1e-2 stop=1e9 dec=40",
              "nz noise start=1e3 stop=1e3 oprobe=VIN iprobe=VIN"]
        L = [x for x in L if not x.startswith("nz noise")]
        L.append("nz (vout 0) noise start=100 stop=1e4 dec=10 iprobe=VIN")
    elif mode == "mc":
        L += ["save vout vinn", "mc montecarlo numruns=200 seed=7 variations=mismatch {", "  opm dc", "}"]
    L.append(extra)
    return "\n".join(L) + "\n"


def run(text, wd, tag):
    os.makedirs(wd, exist_ok=True)
    base = os.path.join(wd, tag)
    open(base + ".scs", "w").write(text)
    with spectre_slot():
        subprocess.run(["spectre", "-64", "+escchars", "-format", "psfascii", "-raw", base + ".raw", "=log", base + ".log", base + ".scs"],
                       cwd=wd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return base


def psf_values(path):
    body = open(path).read().split("\nVALUE\n", 1)[1]
    d = {}
    for m in re.finditer(r'"([^"]+)"\s+(?:"[^"]*"\s+)?(\(([^)]*)\)|[-+0-9.eE]+)', body):
        if m.group(3) is not None:
            a, b = m.group(3).split()[:2]
            d.setdefault(m.group(1), []).append(complex(float(a), float(b)))
        else:
            d.setdefault(m.group(1), []).append(float(m.group(2)))
    return {k: np.array(v) for k, v in d.items()}


def measure(base, CL_pF):
    import behav
    raw = base + ".raw"
    op = psf_values(os.path.join(raw, "op1.dc"))
    ac = psf_values(os.path.join(raw, "ac1.ac"))
    f = ac["freq"].real; H = ac["vout"]
    m = behav.ac_metrics(f, H)
    p = abs(op["VDD:p"][0]) * VDD
    m["power_uW"] = p * 1e6
    m["sys_offset_uV"] = (op["vout"][0] - 0.9) * 1e6     # follower: vout - vinp
    m["vout_dc"] = op["vout"][0]
    try:
        nz = psf_values(os.path.join(raw, "nz.noise"))
        fr = nz["freq"].real
        inn = nz.get("in")
        if inn is None:
            out = nz["out"].real; gain = np.interp(fr, f, np.abs(H))
            inn = out / gain
        m["noise_nV_1k"] = float(np.interp(1e3, fr, np.abs(inn)) * 1e9)
    except Exception as ex:
        m["noise_err"] = str(ex)[:100]
    m["fom"] = m["gbw_MHz"] * CL_pF / (m["power_uW"] / 1000) if m["gbw_MHz"] > 0 else 0
    return m


def mc_offset(sub, CL_pF, ibias, wd, tag="mc"):
    base = run(testbench(sub, CL_pF, ibias, "mc"), wd, tag)
    vals = []
    for fn in sorted(os.listdir(base + ".raw")):
        if "opm" in fn:
            d = psf_values(os.path.join(base + ".raw", fn))
            vals.append(d["vout"][0] - 0.9)
    v = np.array(vals)
    return dict(mc_n=len(v), mc_mean_uV=float(v.mean() * 1e6), mc_sigma_uV=float(v.std() * 1e6))
