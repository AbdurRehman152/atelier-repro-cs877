#!/usr/bin/env python
"""Transistor-level refinement after gm/Id mapping (<=100 Spectre sims, CMA-ES + augmented Lagrangian,
same optimizer as the behavioral Sizer). Constraints = full Table III spec set (gain, GBW, PM, power,
systematic offset, noise @1 kHz, transistor area). Objective = FoM.
Usage: tx_refine.py RUN_TAG SPEC  (e.g. S-4_A3_run07 S-4)"""
import json, math, os, sys, time
import numpy as np, cma
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/atelier_repro/scripts"))
import tx_opamp as tx
import behav
from atelier import SPECS

KEYS = ["I1", "I5", "I9", "I10", "L1", "L3", "L7", "Lbn", "L9", "gmid_in", "C1", "C2", "R1", "R2"]
BOUNDS = dict(I1=(0.1e-6, 20e-6), I5=(0.05e-6, 20e-6), I9=(0.1e-6, 100e-6), I10=(0.1e-6, 100e-6),
              L1=(0.18, 4), L3=(0.18, 4), L7=(0.18, 4), Lbn=(0.5, 4), L9=(0.18, 4), gmid_in=(8, 22),
              C1=(0.1e-12, 5e-12), C2=(0.05e-12, 5e-12), R1=(1e4, 3e5), R2=(1e4, 3e5))


CORNERS = ("NN", "SS", "FF", "SF", "FS")


def batch_netlist(cands, CL, sec="NN"):
    L = ["simulator lang=spectre", "global 0", f'include "{tx.MODELS}" section={sec}']
    an = ["op1 dc", "ac1 ac start=1e-2 stop=1e9 dec=40"]
    saves = []
    for k, (dev, pas) in enumerate(cands):
        L += tx.subckt(dev, pas, f"opamp{k}")
        L += [f"VDD{k} (vdd{k} 0) vsource dc=1.8", f"IB{k} (vdd{k} ib{k}) isource dc={pas['Iref']}",
              f"VIN{k} (vip{k} 0) vsource dc=0.9 mag=1", f"RF{k} (vo{k} vin{k}) resistor r=1e9", f"CF{k} (vin{k} 0) capacitor c=1",
              f"XO{k} (vip{k} vin{k} vo{k} vdd{k} 0 ib{k}) opamp{k}", f"CL{k} (vo{k} 0) capacitor c={CL}p", f"RL{k} (vo{k} 0) resistor r=1e6"]
        saves += [f"vo{k}", f"VDD{k}:p"]
        an.append(f"nz{k} (vo{k} 0) noise start=1e3 stop=1e3 iprobe=VIN{k}")
    L.append("save " + " ".join(saves))
    return "\n".join(L + an) + "\n"


def evaluate_one(cands, CL, wd, tag, sec):
    base = tx.run(batch_netlist(cands, CL, sec), wd, f"{tag}_{sec}")
    out = []
    try:
        op = tx.psf_values(os.path.join(base + ".raw", "op1.dc"))
        ac = tx.psf_values(os.path.join(base + ".raw", "ac1.ac"))
    except Exception as ex:
        return [dict(error=str(ex)[:200]) for _ in cands]
    f = ac["freq"].real
    for k, (dev, pas) in enumerate(cands):
        m = behav.ac_metrics(f, ac[f"vo{k}"])
        m["power_uW"] = abs(op[f"VDD{k}:p"][0]) * 1.8e6
        m["sys_offset_uV"] = (op[f"vo{k}"][0] - 0.9) * 1e6
        try:
            nz = tx.psf_values(os.path.join(base + ".raw", f"nz{k}.noise"))
            m["noise_nV_1k"] = float(abs(nz["in"][0]) * 1e9)
        except Exception:
            m["noise_nV_1k"] = 9e9
        m["area_um2"] = tx.area_um2(dev, pas)
        m["fom"] = m["gbw_MHz"] * CL / (m["power_uW"] / 1000) if m["gbw_MHz"] > 0 else 0.0
        out.append(m)
    import subprocess; subprocess.run(["rm", "-rf", base + ".raw"])
    return out


def evaluate(cands, CL, wd, tag):
    """Nominal metrics + worst case over the 5 process corners (constraints use the worst case)."""
    per = {sec: evaluate_one(cands, CL, wd, tag, sec) for sec in (CORNERS if ROBUST else ("NN",))}
    out = []
    for k in range(len(cands)):
        nom = dict(per["NN"][k])
        ms = [per[s][k] for s in per]
        if any("error" in m for m in ms):
            out.append(dict(error="sim error")); continue
        wc = dict(gain_dB=min(m["gain_dB"] for m in ms), gbw_MHz=min(m["gbw_MHz"] for m in ms), pm_deg=min(m["pm_deg"] for m in ms),
                  power_uW=max(m["power_uW"] for m in ms), sys_offset_uV=max(abs(m["sys_offset_uV"]) for m in ms),
                  noise_nV_1k=max(m["noise_nV_1k"] for m in ms), area_um2=nom["area_um2"])
        nom["wc"] = wc
        out.append(nom)
    return out


ROBUST = os.environ.get("ROBUST", "1") == "1"
# parasitic-aware sizing: ~1.5x the node-to-ground wiring capacitance extracted (Quantus) from the first layout
PARA = dict(v1=35e-15, v2=25e-15, x1=20e-15, x2=15e-15, xr=10e-15, xs=10e-15, vout=60e-15, tail=15e-15) if os.environ.get("PARA") == "1" else {}


def cons(m, sp):
    if "error" in m:
        return [1.0] * 7
    m = m.get("wc", m)
    return [(sp["gain_dB"] - m["gain_dB"]) / sp["gain_dB"], (sp["gbw_MHz"] - m["gbw_MHz"]) / sp["gbw_MHz"],
            (sp["pm_deg"] - m["pm_deg"]) / sp["pm_deg"], (m["power_uW"] - sp["power_uW"]) / sp["power_uW"],
            (abs(m["sys_offset_uV"]) - sp["offset_uV"]) / sp["offset_uV"], (m["noise_nV_1k"] - sp["noise_nV"]) / sp["noise_nV"],
            (m["area_um2"] - sp["area_um2"]) / sp["area_um2"]]


def main(tag, spec, budget=100, pop=10):
    sp = SPECS[spec]; CL = sp["CL_pF"]
    st = json.load(open(os.path.expanduser(f"~/atelier_repro/runs/{tag}/state.json")))
    best = [d for d in st["designs"] if d["label"] == st["summary"]["topology"]][0]
    (dev0, pas0), phys = tx.map_behavioral(best["params"], CL, netlist=best["netlist"])
    wd = os.path.expanduser(f"~/atelier_repro/transistor/runs/{tag}" + ("_robust" if ROBUST else "") + ("_para" if PARA else ""))
    os.makedirs(wd, exist_ok=True)
    logf = open(os.path.join(wd, "refine.log"), "w")
    log = lambda *a: (logf.write(time.strftime("[%H:%M:%S] ") + " ".join(map(str, a)) + "\n"), logf.flush())
    m0 = evaluate([(dev0, pas0)], CL, wd, "mapped")[0]
    log("behavioral design:", json.dumps(best["metrics"]))
    log("gm/Id mapping (no tuning):", json.dumps(m0))
    T = tx.Table()
    if os.environ.get("START"):          # warm start from a previous refined design
        phys = dict(json.load(open(os.environ["START"]))["refined"]["phys"])
    global KEYS
    KEYS = [k for k in KEYS if not (k in ("R1", "R2", "C2") and not phys.get(k))]
    for k in KEYS:
        lo, hi = BOUNDS[k]
        phys[k] = min(max(phys.get(k, lo) or lo, lo * 1.0001), hi * 0.9999)
    lo = np.log10([BOUNDS[k][0] for k in KEYS]); hi = np.log10([BOUNDS[k][1] for k in KEYS])
    u0 = (np.log10([phys[k] for k in KEYS]) - lo) / (hi - lo)
    fixed = {k: v for k, v in phys.items() if k not in KEYS}
    to_p = lambda u: {**fixed, **{k: float(10 ** (lo[i] + np.clip(u[i], 0, 1) * (hi[i] - lo[i]))) for i, k in enumerate(KEYS)}}
    cache = {}; key = lambda u: tuple(np.round(u, 12))
    f = lambda u: -math.log10(max(cache[key(u)].get("fom", 0), 1e-3)) if "error" not in cache[key(u)] else 10
    g = lambda u: cons(cache[key(u)], sp)
    es = cma.CMAEvolutionStrategy(list(np.clip(u0, 0.02, 0.98)), 0.15, {"bounds": [0, 1], "popsize": pop, "seed": 11, "verbose": -9,
                                                                         "tolfun": 0, "tolx": 0, "tolstagnation": 0, "tolflatfitness": 0})
    cfun = cma.ConstrainedFitnessAL(f, g, find_feasible_first=True)
    allv, n, gen = [], 0, 0
    while n < budget:
        X = es.ask()
        P = [to_p(u) for u in X]
        cands = [tx.build(p, T) for p in P]
        if PARA:
            for dv, ps in cands:
                ps["par"] = dict(PARA)
        res = evaluate(cands, CL, wd, f"g{gen:02d}")
        for u, p, m in zip(X, P, res):
            cache[key(u)] = m; n += 1
            m["ncv"] = sum(max(c, 0) for c in cons(m, sp))
            allv.append(dict(phys=p, metrics=m))
            log(f"sim {n:3d}", json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()}))
        es.tell(X, [cfun(u) for u in X]); cfun.update(es); gen += 1
    feas = [a for a in allv if a["metrics"]["ncv"] == 0]
    bestv = max(feas, key=lambda a: a["metrics"]["fom"]) if feas else min(allv, key=lambda a: a["metrics"]["ncv"])
    dev, pas = tx.build(bestv["phys"], T)
    json.dump(dict(source=tag, spec=spec, behavioral=best, mapped=dict(metrics=m0, phys=phys), refined=bestv,
                   devices=dev, passives={k: v for k, v in pas.items()}), open(os.path.join(wd, "refined.json"), "w"), indent=1, default=str)
    log("BEST", json.dumps(bestv["metrics"]))
    print(json.dumps(bestv["metrics"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
