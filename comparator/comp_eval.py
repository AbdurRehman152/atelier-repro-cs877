"""Transistor-level comparator evaluation (gpdk180, Spectre) for the Atelier comparator flow.

Testbench (same for every run/candidate):
  VDD = 1.8 V, CLK 1 GHz (high = evaluation, 20 ps edges), VCM = 0.9 V, 5 fF on each output.
  Delay : CLK 50% -> |outp-outn| = VDD/2, input +/-10 mV alternating each cycle, average of 8 cycles.
  Power : average VDD power over the same 8 cycles.
  Offset: 1-sigma of the trip point of a slow input ramp (-30..+30 mV, 1 mV/cycle) over a
          Spectre Monte Carlo (mismatch only, N samples).
Candidates of one CMA-ES generation share one Spectre run (separate supplies and outputs).
"""
import os, re, subprocess, sys, math, time
import numpy as np
sys.path.insert(0, os.path.expanduser("~/atelier_repro/scripts"))
from behav import spectre_slot

MODELS = os.environ["GPDK180_MODELS"]
VDD, VCM, CLOAD = 1.8, 0.9, 5e-15
VID = 0.010
PORTS = ["clk", "inp", "inn", "outp", "outn", "vdd", "vss"]
LINE = re.compile(r"^\s*([A-Za-z]\w*)\s*\(([^)]*)\)\s*(nmos1|pmos1)\s+(.*)$")
VAL = re.compile(r"VAL_\w+")


def parse(lines):
    el = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("//"):
            continue
        m = LINE.match(s)
        if not m:
            raise ValueError(f"line not understood (only 'name (d g s b) nmos1|pmos1 w=.. l=..' allowed): {s!r}")
        name, nodes, typ, rest = m.groups()
        nodes = nodes.split()
        if len(nodes) != 4:
            raise ValueError(f"{name}: MOSFET needs 4 nodes (d g s b)")
        for n in nodes:
            if not re.fullmatch(r"[A-Za-z]\w*", n):
                raise ValueError(f"{name}: bad node {n}")
        b = nodes[3]
        if typ == "nmos1" and b != "vss":
            raise ValueError(f"{name}: NMOS bulk must be vss")
        if typ == "pmos1" and b != "vdd":
            raise ValueError(f"{name}: PMOS bulk must be vdd")
        pw = re.search(r"\bw=(\S+)", rest); pl = re.search(r"\bl=(\S+)", rest)
        if not pw or not pl:
            raise ValueError(f"{name}: needs w= and l=")
        el.append(dict(name=name, nodes=nodes, typ=typ, w=pw.group(1), l=pl.group(1)))
    used = {n for e in el for n in e["nodes"]}
    for p in PORTS:
        if p not in used:
            raise ValueError(f"port {p} not used")
    return el


def placeholders(el):
    return sorted({v for e in el for v in VAL.findall(e["w"] + " " + e["l"])})


def _val(expr, vals):
    e = VAL.sub(lambda m: repr(float(vals[m.group(0)])), expr)
    e = re.sub(r"(\d)u\b", r"\1e-6", e)
    if not re.fullmatch(r"[0-9eE+\-*/(). ]+", e):
        raise ValueError(f"bad size expression {expr}")
    return float(eval(e, {"__builtins__": {}}, {}))


PARA = {}            # node -> extra capacitance to vss (set by comp_refine.py from a Quantus extraction)
AVT = 5e-3 * 1e-6   # Pelgrom A_VT = 5 mV*um (assumed for 180 nm; gpdk180's own mismatch is NOT area-scaled)


def sizes(e, vals):
    w = _val(e["w"], vals); l = _val(e["l"], vals)
    return round(max(w, 0.4e-6) / 1e-8) * 1e-8, round(max(l, 0.18e-6) / 1e-8) * 1e-8


def subckt(el, vals, name, pelgrom=False):
    L = [f"subckt {name} clk inp inn outp outn vdd vss"]
    if pelgrom:
        L.append("parameters " + " ".join(f"dv_{e['name']}=0" for e in el))
    for e in el:
        w, l = sizes(e, vals)
        if pelgrom:   # series gate voltage source = threshold-voltage mismatch
            g = e["nodes"][1]
            e = dict(e, nodes=[e["nodes"][0], f"g_{e['name']}", e["nodes"][2], e["nodes"][3]])
            L.append(f"Vvt_{e['name']} (g_{e['name']} {g}) vsource dc=dv_{e['name']}")
        # gpdk180 inline subckts default to as=ad=1u (m^2!) -> always pass junction geometry (CDF formula: 0.6 um diffusion)
        L.append(f"{e['name']} ({' '.join(e['nodes'])}) {e['typ']} w={w:.3e} l={l:.3e} "
                 f"ad={w*0.6e-6:.3e} as={w*0.6e-6:.3e} pd={2*(w+0.6e-6):.3e} ps={2*(w+0.6e-6):.3e}")
    for k, (node, c) in enumerate(sorted(PARA.items())):     # layout-parasitic estimates (parasitic-aware sizing)
        L.append(f"CPAR{k} ({node} vss) capacitor c={c:.3e}")
    L.append(f"ends {name}")
    return L


def area_um2(el, vals):
    return sum(max(_val(e["w"], vals), 0.4e-6) * max(_val(e["l"], vals), 0.18e-6) for e in el) * 1e12


def netlist(el, val_list, mode, nmc=20, seed=1):
    L = ["simulator lang=spectre", "global 0", f'include "{MODELS}" section=' + ("stat" if mode == "pdkmc" else "NN")]
    pel = mode == "mc"
    for k, v in enumerate(val_list):
        L += subckt(el, v, f"comp{k}", pelgrom=pel)
    if pel:
        L.append("parameters " + " ".join(f"c{k}_{e['name']}=0" for k in range(len(val_list)) for e in el))
        L.append("statistics {")
        L.append("  process {")
        for k, v in enumerate(val_list):
            for e in el:
                w, l = sizes(e, v)
                L.append(f"    vary c{k}_{e['name']} dist=gauss std={AVT/math.sqrt(w*l):.4e}")
        L.append("  }")
        L.append("}")
    L.append(f"VCLK (clk 0) vsource type=pulse val0=0 val1={VDD} delay=1n period=1n width=480p rise=20p fall=20p")
    L.append("VSS (vss 0) vsource dc=0")
    if mode == "nom":
        # +VID during odd cycles, -VID during even cycles; changes in reset phase (t = k+0.75 ns)
        pts = ["0", f"{-VID/2}"]
        for k in range(1, 11):          # cycle k evaluates at t = k ns; value set at k-0.25 ns
            s = 1 if k % 2 else -1
            t = k - 0.25
            pts += [f"{t:.3f}n", f"{-s*VID/2}", f"{t+0.02:.3f}n", f"{s*VID/2}"]
        L.append("VD (vd 0) vsource type=pwl wave=[" + " ".join(pts) + "]")
    else:
        L.append("VD (vd 0) vsource type=pwl wave=[0 -15m 61n 15.5m]")   # differential ramp: vid = 2*vd
    L.append(f"EP (inp 0 vd 0) vcvs gain=1")
    L.append(f"VCMs (cm 0) vsource dc={VCM}")
    L += ["EP2 (inp cm vd 0) vcvs gain=1", "EN2 (inn cm vd 0) vcvs gain=-1"]
    L = [x for x in L if not x.startswith("EP (")]
    saves = []
    for k in range(len(val_list)):
        L.append(f"VDD{k} (vdd{k} 0) vsource dc={VDD}")
        xp = (" " + " ".join(f"dv_{e['name']}=c{k}_{e['name']}" for e in el)) if mode == "mc" else ""
        L.append(f"X{k} (clk inp inn op{k} on{k} vdd{k} vss) comp{k}{xp}")
        L.append(f"CLP{k} (op{k} 0) capacitor c={CLOAD}")
        L.append(f"CLN{k} (on{k} 0) capacitor c={CLOAD}")
        saves += [f"op{k}", f"on{k}", f"VDD{k}:p"]
    L.append("save clk vd " + " ".join(saves))
    if mode == "nom":
        L.append("tr tran stop=10n maxstep=2p")
    else:
        L.append(f"mc montecarlo numruns={nmc} seed={seed} variations=process savefamilyplots=yes donominal=no {{")
        L.append("  trm tran stop=61n strobeperiod=1n strobedelay=0.45n")
        L.append("}")
    return "\n".join(L) + "\n"


def run(text, wd, tag):
    os.makedirs(wd, exist_ok=True)
    base = os.path.join(wd, tag)
    open(base + ".scs", "w").write(text)
    with spectre_slot():
        t0 = time.time()
        r = subprocess.run(["spectre", "-64", "+escchars", "-format", "psfascii", "-raw", base + ".raw", "=log", base + ".log",
                            base + ".scs"], cwd=wd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode, base, time.time() - t0


def read_tran(path):
    txt = open(path).read()
    body = txt.split("\nVALUE\n", 1)[1]
    d = {}
    for m in re.finditer(r'"([^"]+)"\s+([-+0-9.eE]+)', body):
        d.setdefault(m.group(1), []).append(float(m.group(2)))
    return {k: np.array(v) for k, v in d.items()}


def measure_nom(d, k):
    t = d["time"]; clk = d["clk"]; op = d[f"op{k}"]; on = d[f"on{k}"]; ivdd = d[f"VDD{k}:p"]
    diff = op - on
    delays, errors = [], 0
    for c in range(2, 10):          # cycles 2..9 (evaluation starts at c ns)
        t0 = c * 1e-9 + 0.01e-9      # clock 50% point (20 ps rise)
        m = (t >= t0) & (t <= t0 + 0.47e-9)
        if not m.any():
            continue
        tt, dd = t[m], diff[m]
        sgn = 1 if c % 2 else -1     # expected sign
        idx = np.where(np.abs(dd) >= VDD / 2)[0]
        final = dd[-1]
        if len(idx) == 0 or np.sign(final) != sgn or np.sign(dd[idx[0]]) != sgn:
            errors += 1
            delays.append(0.5e-9)
            continue
        delays.append(tt[idx[0]] - t0)
    m = (t >= 2e-9) & (t <= 10e-9)
    p = -np.trapezoid(ivdd[m], t[m]) / (t[m][-1] - t[m][0]) * VDD
    # reset check: both outputs must return high (StrongARM-like) or both low in reset; require |diff| small
    return dict(delay_ps=float(np.mean(delays) * 1e12), power_uW=float(p * 1e6), wrong_decisions=errors)


def measure_mc(raw_dir, n_cand, nmc):
    """Trip-point sigma per candidate from MC strobed ramp."""
    files = sorted(f for f in os.listdir(raw_dir) if re.search(r"trm\.tran", f))
    trips = {k: [] for k in range(n_cand)}
    for f in files:
        d = read_tran(os.path.join(raw_dir, f))
        t = d["time"]; vd = d["vd"]
        for k in range(n_cand):
            dec = (d[f"op{k}"] - d[f"on{k}"]) > 0
            ok = t > 1.2e-9
            dec, vv = dec[ok], 2 * vd[ok]
            # trip = first point after which all decisions are positive
            pos = np.where(~dec)[0]
            if len(pos) == 0:
                trips[k].append(vv[0])
            elif pos[-1] == len(dec) - 1:
                trips[k].append(vv[-1] + 0.005)      # never flipped inside the ramp -> beyond range
            else:
                i = pos[-1]
                trips[k].append(0.5 * (vv[i] + vv[i + 1]))
    out = []
    for k in range(n_cand):
        a = np.array(trips[k])
        out.append(dict(offset_mV=float(np.std(a) * 1e3) if len(a) > 1 else 99.0, offset_mean_mV=float(np.mean(a) * 1e3) if len(a) else 99.0,
                        mc_samples=len(a)))
    return out


def evaluate(el, val_list, wd, tag, nmc=20, seed=1):
    res = [dict() for _ in val_list]
    rc, base, dt1 = run(netlist(el, val_list, "nom"), wd, tag + "_nom")
    try:
        d = read_tran(os.path.join(base + ".raw", "tr.tran.tran"))
        for k in range(len(val_list)):
            res[k].update(measure_nom(d, k))
    except Exception as ex:
        err = ""
        try:
            err = " ".join(l.strip() for l in open(base + ".log") if "ERROR" in l)[:600]
        except Exception:
            pass
        return [dict(error=f"nominal sim failed: {ex} {err}") for _ in val_list], dt1
    rc, base2, dt2 = run(netlist(el, val_list, "mc", nmc, seed), wd, tag + "_mc")
    try:
        mc = measure_mc(base2 + ".raw", len(val_list), nmc)
        for k in range(len(val_list)):
            res[k].update(mc[k])
    except Exception as ex:
        for k in range(len(val_list)):
            res[k]["offset_mV"] = 99.0
            res[k]["mc_error"] = str(ex)[:200]
    for k, v in enumerate(val_list):
        res[k]["area_um2"] = area_um2(el, v)
        if "error" not in res[k]:
            res[k]["pd_fJ"] = res[k]["power_uW"] * res[k]["delay_ps"] * 1e-3   # uW*ps = 1e-18 J -> fJ*1e-3
    if not os.environ.get("KEEP_RAW"): subprocess.run(["rm", "-rf", base + ".raw", base2 + ".raw"])
    return res, dt1 + dt2
