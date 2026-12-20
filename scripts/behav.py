"""Behavioral-level opamp evaluation with Cadence Spectre (command line).

Netlist templates come from the Analyzer agent and use VAL_* placeholders.
Every candidate parameter vector is one "simulation" (paper's budget unit);
a whole CMA-ES population is placed side by side in ONE Spectre netlist
(independent sub-circuits with prefixed node names) to save start-up time.
"""
import fcntl, math, os, re, subprocess, time, uuid
from contextlib import contextmanager
import numpy as np

SPECTRE = "spectre"
VDD = 1.8
GM_OVER_ID = 15.0
KT = 1.380649e-23 * 300.0
RL = 1e6
SEM_DIR = os.path.expanduser("~/atelier_repro/runs/.spectre_slots")
MAX_PAR = 2            # user rule: at most 2 Spectre jobs at once

LINE_RE = re.compile(r"^\s*([A-Za-z_][\w]*)\s*\(([^)]*)\)\s*(\w+)\s*(.*)$")
VAL_RE = re.compile(r"VAL_[A-Za-z0-9_]+")
CPAR_RE = re.compile(r"(COUT|CIN)\(\s*([^,()]+)\s*,\s*([^()]+)\s*\)")
MAIN_NODES = {"vin", "v1", "v2", "vout"}
NODE_OK = re.compile(r"^(0|vin|v1|v2|vout|vd\d*|x\w*)$")


def ft_of(a):
    """Transit frequency vs. stage intrinsic gain A=gm*ro in 180 nm at gm/Id=15
    (A ~ 60*L[um], fT ~ 0.7 GHz/L[um]^2 -> fT = 2e12/A^2, capped at 5 GHz)."""
    return min(5e9, 2e12 / a ** 2)


def cin(g, a):
    """Gate capacitance a stage presents at its INPUT node."""
    return g / (2 * math.pi * ft_of(a))


def cout(g, a):
    """Drain/junction capacitance at a stage OUTPUT node."""
    return 5e-15 + 0.5 * g / (2 * math.pi * ft_of(a))


@contextmanager
def spectre_slot():
    """Global (cross-process) semaphore: at most MAX_PAR Spectre jobs."""
    os.makedirs(SEM_DIR, exist_ok=True)
    while True:
        for i in range(MAX_PAR):
            f = open(os.path.join(SEM_DIR, f"slot{i}"), "w")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                f.close()
                continue
            try:
                yield i
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
                f.close()
            return
        time.sleep(0.2)


# ---------------------------------------------------------------- parsing
def parse_netlist(lines):
    """Return list of dict(name, nodes, type, params) or raise ValueError."""
    elems = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("//") or s.startswith("*"):
            continue
        m = LINE_RE.match(s)
        if not m:
            raise ValueError(f"cannot parse line: {s!r}")
        name, nodes, typ, rest = m.groups()
        nodes = nodes.split()
        if typ not in ("vccs", "resistor", "capacitor"):
            raise ValueError(f"element type {typ!r} not allowed (line {s!r})")
        need = 4 if typ == "vccs" else 2
        if len(nodes) != need:
            raise ValueError(f"{name}: {typ} needs {need} nodes, got {nodes}")
        for n in nodes:
            if not NODE_OK.match(n):
                raise ValueError(f"{name}: node {n!r} not allowed (use vin,v1,v2,vout,0,x<k>,vd)")
        pm = re.match(r"^(gm|r|c)\s*=\s*(.+)$", rest.strip())
        if not pm:
            raise ValueError(f"{name}: expected gm=/r=/c= parameter, got {rest!r}")
        elems.append(dict(name=name, nodes=nodes, type=typ, key=pm.group(1), expr=pm.group(2).strip(), line=s))
    names = [e["name"] for e in elems]
    if len(set(names)) != len(names):
        raise ValueError("duplicate element names")
    used = set(n for e in elems for n in e["nodes"])
    for n in MAIN_NODES:
        if n not in used:
            raise ValueError(f"node {n} missing")
    return elems


def placeholders(elems):
    s = set()
    for e in elems:
        s.update(VAL_RE.findall(e["expr"]))
    return sorted(s)


def eval_expr(expr, vals):
    def sub(m):
        return repr(float(vals[m.group(0)]))
    e = VAL_RE.sub(sub, expr)
    e = CPAR_RE.sub(lambda m: repr((cout if m.group(1) == "COUT" else cin)(_num(m.group(2)), _num(m.group(3)))), e)
    return _num(e)


def _num(e):
    e = e.strip()
    if not re.fullmatch(r"[0-9eE+\-*/(). ]+", e):
        raise ValueError(f"bad expression {e!r}")
    return float(eval(e, {"__builtins__": {}}, {}))


def stage_info(elems):
    """vccs list with polarity, input/output node."""
    st = []
    for e in elems:
        if e["type"] != "vccs":
            continue
        p, n, ps, ns = e["nodes"]
        if ns != "0":
            raise ValueError(f"{e['name']}: control negative node must be 0")
        if p == "0":
            sign, out = "+", n
        elif n == "0":
            sign, out = "-", p
        else:
            raise ValueError(f"{e['name']}: output must be referenced to 0")
        st.append(dict(name=e["name"], sign=sign, inp=ps, out=out, expr=e["expr"]))
    return st


def derive_paths(elems):
    """Recover compensation paths from a netlist (used for the self-check)."""
    st = stage_info(elems)
    paths, mains = set(), set()
    main_def = {("vin", "v1", "-"), ("v1", "v2", "+"), ("v2", "vout", "-")}
    for s in st:
        key = (s["inp"], s["out"], s["sign"])
        if key in main_def and key not in mains:
            mains.add(key)
        elif s["inp"] == "v2" and s["out"].startswith("vd"):
            paths.add("DFCSTAGE")
        else:
            paths.add(f"GM({s['inp']}->{s['out']},{s['sign']})")
    if mains != main_def:
        raise ValueError(f"main stages wrong or missing: found {sorted(mains)}; need vin->v1(-), v1->v2(+), v2->vout(-)")
    caps = [e for e in elems if e["type"] == "capacitor" and "COUT" not in e["expr"] and "CIN" not in e["expr"]]
    ress = [e for e in elems if e["type"] == "resistor" and "VAL_A" not in e["expr"].split("/")[0]]
    xnodes = {}
    for e in caps + ress:
        for n in e["nodes"]:
            if n.startswith("x"):
                xnodes.setdefault(n, []).append(e)
    used = set()
    for x, lst in xnodes.items():
        r = [e for e in lst if e["type"] == "resistor"]
        c = [e for e in lst if e["type"] == "capacitor"]
        if len(r) != 1 or len(c) != 1:
            raise ValueError(f"internal node {x} must join exactly one resistor and one capacitor")
        a = [n for n in r[0]["nodes"] if n != x][0]
        b = [n for n in c[0]["nodes"] if n != x][0]
        order = ["vin", "v1", "v2", "vout", "0"]
        a, b = sorted([a, b], key=lambda n: order.index(n) if n in order else 9)
        paths.add(f"RC({a},{b})")
        used.add(r[0]["name"]); used.add(c[0]["name"])
    for e in caps:
        if e["name"] in used:
            continue
        a, b = e["nodes"]
        if a.startswith("vd") or b.startswith("vd"):
            paths.add("DFCCAP")
            continue
        order = ["vin", "v1", "v2", "vout", "0"]
        a, b = sorted([a, b], key=lambda n: order.index(n) if n in order else 9)
        paths.add(f"C({a},{b})")
    if "DFCSTAGE" in paths and "DFCCAP" in paths:
        paths -= {"DFCSTAGE", "DFCCAP"}
        paths.add("DFC(v2)")
    for e in ress:
        if e["name"] not in used:
            raise ValueError(f"resistor {e['name']} is not part of a series RC path")
    # parasitics present for every stage?
    for s in st:
        g = VAL_RE.findall(s["expr"])
        ro = [e for e in elems if e["type"] == "resistor" and s["out"] in e["nodes"] and "0" in e["nodes"] and any(x in e["expr"] for x in g)]
        co = [e for e in elems if e["type"] == "capacitor" and s["out"] in e["nodes"] and "0" in e["nodes"] and "COUT" in e["expr"] and any(x in e["expr"] for x in g)]
        if not ro or not co:
            raise ValueError(f"stage {s['name']} lacks its RO (r=VAL_A/VAL_G) or CO (COUT) parasitics at its output node {s['out']}")
        if s["inp"] != "vin":
            ci = [e for e in elems if e["type"] == "capacitor" and s["inp"] in e["nodes"] and "0" in e["nodes"] and "CIN" in e["expr"] and any(x in e["expr"] for x in g)]
            if not ci:
                raise ValueError(f"stage {s['name']} lacks its input gate capacitance CI (c=CIN(VAL_G,VAL_A)) at its input node {s['inp']}")
    return paths


def power_W(elems, vals):
    p = 0.0
    for s in stage_info(elems):
        gm = eval_expr(s["expr"], vals)
        k = 2.0 if (s["inp"] == "vin" or s["sign"] == "+") else 1.0
        p += VDD * k * gm / GM_OVER_ID
    return p


def noise_white(elems, vals):
    """Input-referred white (thermal) noise estimate nV/rtHz from the input stage(s):
    diff pair + equal-gm load: Sv = 2 * 2 * (8kT/3)/gm1 = 32kT/(3 gm1)."""
    gin = sum(eval_expr(s["expr"], vals) for s in stage_info(elems) if s["inp"] == "vin" and s["out"] == "v1")
    return math.sqrt(32 * KT / (3 * gin)) * 1e9


# ---------------------------------------------------------------- simulate
def _inst_lines(elems, vals, pre):
    out = []
    for e in elems:
        nodes = " ".join("0" if n == "0" else f"{pre}{n}" for n in e["nodes"])
        v = eval_expr(e["expr"], vals)
        out.append(f"{pre}{e['name']} ({nodes}) {e['type']} {e['key']}={v:.6e}")
    return out


def build_batch(elems, val_list, CL_pF):
    L = ["simulator lang=spectre", "global 0",
         "opts options save=selected rawfmt=psfascii temp=27"]
    saves = []
    for k, vals in enumerate(val_list):
        pre = f"c{k}_"
        L.append(f"// candidate {k}")
        L.append(f"{pre}VIN ({pre}vin 0) vsource dc=0 mag=1")
        L += _inst_lines(elems, vals, pre)
        L.append(f"{pre}RL ({pre}vout 0) resistor r={RL:g}")
        L.append(f"{pre}CL ({pre}vout 0) capacitor c={CL_pF}p")
        saves.append(f"{pre}vout")
    L.append("save " + " ".join(saves))
    L.append("ac1 ac start=1e-3 stop=1e10 dec=40")
    return "\n".join(L) + "\n"


def run_spectre(text, workdir, tag):
    os.makedirs(workdir, exist_ok=True)
    base = os.path.join(workdir, tag)
    with open(base + ".scs", "w") as f:
        f.write(text)
    with spectre_slot():
        t0 = time.time()
        r = subprocess.run([SPECTRE, "-64", "+escchars", "-format", "psfascii", "-raw", base + ".raw",
                            "=log", base + ".log", base + ".scs"], cwd=workdir,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        dt = time.time() - t0
    return r.returncode, base, dt


def read_psfascii(path):
    data, freqs = {}, []
    with open(path) as f:
        txt = f.read()
    body = txt.split("\nVALUE\n", 1)[1]
    for m in re.finditer(r'"([^"]+)"\s+(\(([^)]*)\)|[-+0-9.eE]+)', body):
        name = m.group(1)
        if m.group(3) is not None:
            re_, im = m.group(3).split()
            data.setdefault(name, []).append(complex(float(re_), float(im)))
        else:
            if name == "freq":
                freqs.append(float(m.group(2)))
    return np.array(freqs), {k: np.array(v) for k, v in data.items()}


def ac_metrics(f, H):
    mag = np.abs(H)
    ph = np.unwrap(np.angle(H)) * 180 / np.pi
    gain_db = 20 * np.log10(mag[0])
    res = dict(gain_dB=float(gain_db), gbw_MHz=0.0, pm_deg=-180.0)
    if H[0].real <= 0:          # wrong DC sign => positive feedback in a follower
        res["note"] = "negative DC gain"
        return res
    above = mag >= 1.0
    if not above[0]:
        return res
    idx = np.where(above[:-1] & ~above[1:])[0]
    if len(idx) == 0:
        res["note"] = "no unity crossing"
        return res
    pms = []
    for i in idx:
        lf = np.log10(f[i]) + (0 - np.log10(mag[i])) * (np.log10(f[i + 1]) - np.log10(f[i])) / (np.log10(mag[i + 1]) - np.log10(mag[i]))
        w = (lf - np.log10(f[i])) / (np.log10(f[i + 1]) - np.log10(f[i]))
        phu = ph[i] + w * (ph[i + 1] - ph[i])
        pm = (180.0 + (phu - ph[0]) + 180.0) % 360.0 - 180.0   # wrap to (-180, 180]
        pms.append(pm)
    res["gbw_MHz"] = float(10 ** lf / 1e6)              # last (highest) unity crossing
    res["pm_deg"] = float(min(pms))                      # worst crossing
    res["n_unity_crossings"] = int(len(idx))
    return res


def evaluate_batch(elems, val_list, CL_pF, workdir, tag):
    """Simulate all candidates in one Spectre run; return list of metric dicts."""
    txt = build_batch(elems, val_list, CL_pF)
    rc, base, dt = run_spectre(txt, workdir, tag)
    out = []
    try:
        f, d = read_psfascii(os.path.join(base + ".raw", "ac1.ac"))
    except Exception as ex:  # simulation failed
        err = ""
        try:
            err = "\n".join(l for l in open(base + ".log") if "ERROR" in l or "error" in l)[:800]
        except Exception:
            pass
        return [dict(error=f"spectre rc={rc}: {ex} {err}") for _ in val_list], dt
    for k, vals in enumerate(val_list):
        m = ac_metrics(f, d[f"c{k}_vout"])
        st, mx = is_stable(elems, vals, CL_pF, closed=True)
        m["cl_stable"] = st
        if not st:                     # unstable unity-gain follower: PM is meaningless
            m["pm_bode"] = m["pm_deg"]
            m["pm_deg"] = -180.0
        m["power_uW"] = power_W(elems, vals) * 1e6
        m["noise_nV"] = noise_white(elems, vals)
        m["fom"] = (m["gbw_MHz"] * CL_pF / (m["power_uW"] / 1000.0)) if m["gbw_MHz"] > 0 else 0.0
        out.append(m)
    # keep disk small: remove raw after parsing
    subprocess.run(["rm", "-rf", base + ".raw"])
    return out, dt


def closed_loop_check(elems, vals, CL_pF, gbw_MHz, workdir, tag):
    """Unity-gain follower step response: settles without sustained oscillation?"""
    stop = max(40.0 / (gbw_MHz * 1e6), 1e-6)
    L = ["simulator lang=spectre", "global 0", "opts options save=selected rawfmt=psfascii",
         "E0 (vin 0 vs vout) vcvs gain=1",
         f"VS (vs 0) vsource type=pulse val0=0 val1=10m delay={stop/20:.3e} rise={stop/2000:.3e} width=1",
         *_inst_lines(elems, vals, ""), f"RL (vout 0) resistor r={RL:g}", f"CL (vout 0) capacitor c={CL_pF}p",
         "save vout", f"tr tran stop={stop:.4e} maxstep={stop/4000:.3e}"]
    rc, base, dt = run_spectre("\n".join(L) + "\n", workdir, tag)
    try:
        txt = open(os.path.join(base + ".raw", "tr.tran.tran")).read().split("\nVALUE\n", 1)[1]
        vals_ = [float(x) for x in re.findall(r'"vout"\s+([-+0-9.eE]+)', txt)]
        v = np.array(vals_)
        tail = v[int(len(v) * 0.8):]
        ok = bool(np.max(np.abs(tail - 0.01)) < 0.5e-3)
        return dict(stable=ok, final_mV=float(v[-1] * 1e3), tail_dev_mV=float(np.max(np.abs(tail - 0.01)) * 1e3), sim_s=dt)
    except Exception as ex:
        return dict(stable=False, error=str(ex), sim_s=dt)


# ---------------------------------------------------------------- stability
def poles(elems, vals, CL_pF, closed=True):
    """Poles of the linear netlist (MNA generalized eigenvalues).
    closed=True: unity-gain follower (vin = -vout, i.e. negative feedback, source zeroed).
    closed=False: open loop with vin grounded."""
    from scipy.linalg import eig
    nodes = sorted({n for e in elems for n in e["nodes"] if n != "0"} | {"vout"})
    idx = {n: i for i, n in enumerate(nodes)}
    N = len(nodes) + 1                     # + branch current of the input constraint
    G = np.zeros((N, N)); C = np.zeros((N, N))

    def stamp(M, a, b, y):
        for (p, q, s) in ((a, a, 1), (b, b, 1), (a, b, -1), (b, a, -1)):
            if p != "0" and q != "0":
                M[idx[p], idx[q]] += s * y
    for e in elems:
        v = eval_expr(e["expr"], vals)
        if e["type"] == "resistor":
            stamp(G, *e["nodes"], 1.0 / v)
        elif e["type"] == "capacitor":
            stamp(C, *e["nodes"], v)
        else:
            p, n, ps, ns = e["nodes"]
            for (row, sr) in ((p, 1), (n, -1)):
                for (col, sc) in ((ps, 1), (ns, -1)):
                    if row != "0" and col != "0":
                        G[idx[row], idx[col]] += sr * sc * v
    stamp(G, "vout", "0", 1.0 / RL)
    stamp(C, "vout", "0", CL_pF * 1e-12)
    k = N - 1
    i_in = idx["vin"]
    G[i_in, k] += 1.0                       # source current into vin
    G[k, i_in] = 1.0                        # constraint row
    if closed:
        G[k, idx["vout"]] = 1.0             # v(vin) + v(vout) = 0
    w = eig(G, -C, right=False)
    w = w[np.isfinite(w)]
    return w


def is_stable(elems, vals, CL_pF, closed=True):
    w = poles(elems, vals, CL_pF, closed)
    if len(w) == 0:
        return True, 0.0
    mx = float(np.max(w.real))
    scale = float(np.max(np.abs(w))) or 1.0
    return bool(mx < 1e-9 * scale), mx
