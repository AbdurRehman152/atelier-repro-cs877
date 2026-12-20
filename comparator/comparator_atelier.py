#!/usr/bin/env python
"""Atelier comparator flow (paper Sec. IV-D): Selector -> Analyzer -> Sizer (CMA-ES+AL, 100 transistor-level
simulations, gpdk180) -> Decider. No topology modification (as in the paper).
Spec (paper eq. 4): max FoM = -Power*Delay  s.t. Power < 100 uW, Delay < 100 ps, Offset < 10 mV; 1.8 V, 1 GHz.
Usage: comparator_atelier.py --run 1
"""
import argparse, json, math, os, random, sys, time
import numpy as np
import cma
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/atelier_repro/scripts"))
import comp_eval as ce
from atelier import Agent, Log, append_csv as _unused  # reuse the LLM agent wrapper + logger

ROOT = os.path.expanduser("~/atelier_repro")
KB = json.load(open(os.path.join(ROOT, "kb", "comparator_kb.json")))
SPEC = dict(power_uW=100.0, delay_ps=100.0, offset_mV=10.0)
BUDGET, POP, NMC = 100, 10, 20
SPEC_TXT = ("Design a clocked comparator in a 180 nm CMOS process (gpdk180, nmos1/pmos1) with a 1.8 V supply at a 1 GHz clock. "
            "Constraints: Power < 100 uW, Delay < 100 ps, input-referred Offset < 10 mV. Objective: maximize FoM = -Power*Delay.")


def g_of(m):
    if "error" in m:
        return [1.0, 1.0, 1.0, 1.0]
    return [(m["power_uW"] - SPEC["power_uW"]) / SPEC["power_uW"], (m["delay_ps"] - SPEC["delay_ps"]) / SPEC["delay_ps"],
            (m["offset_mV"] - SPEC["offset_mV"]) / SPEC["offset_mV"], m["wrong_decisions"] / 8.0]


def ncv(m):
    return sum(max(x, 0.0) for x in g_of(m))


def selector(agent):
    prompt = f"""## Inputs
Design specifications: {SPEC_TXT}

## Knowledge (retrieved: comparator topology selection)
{json.dumps(KB['topology_selection'], indent=1)}

## Chain of thought
Step 1 (Classify spec values): classify the speed, power and offset requirements qualitatively.
Step 2 (Select a topology): select the most suitable topology from the knowledge base with reasons.

## Output JSON keys
"qualitative_spec_values": string, "selected_topology": one of {list(KB['topology_selection'])}, "reasons": string"""
    def chk(js):
        if js["selected_topology"] not in KB["topology_selection"]:
            raise ValueError("selected_topology must be a knowledge-base name")
    return agent.call("Selector Agent", prompt, ["qualitative_spec_values", "selected_topology", "reasons"], chk)


def analyzer(agent, topo, wd):
    prompt = f"""## Inputs
Selected topology: {topo}: {KB['topology_selection'][topo]}

## Knowledge (retrieved: netlist generation)
{json.dumps(KB['netlist_generation'], indent=1)}

## Knowledge (design-specific)
{json.dumps({k: KB['design_specific_knowledge'][k] for k in ('W', 'L')}, indent=1)}

## Chain of thought
Step 1 (Convert to netlist): write the transistor netlist lines of the selected topology.
Step 2 (Identify parameters): list every VAL_ placeholder (symmetric devices share placeholders).
Step 3 (Determine parameter bounds): [lower, upper] in metres for every placeholder, inside the knowledge ranges.

## Output JSON keys
"netlist": list of strings, "design_parameters": list of strings, "parameter_bounds": object placeholder -> [lower, upper]"""
    def chk(js):
        el = ce.parse(js["netlist"])
        ph = ce.placeholders(el)
        miss = [p for p in ph if p not in js["parameter_bounds"]]
        if miss:
            raise ValueError(f"no bounds for {miss}")
        mid = {p: math.sqrt(float(js["parameter_bounds"][p][0]) * float(js["parameter_bounds"][p][1])) for p in ph}
        r, _ = ce.evaluate(el, [mid], wd, f"syntax_{int(time.time())}", nmc=4)
        if "error" in r[0]:
            raise ValueError("Spectre could not simulate the netlist: " + r[0]["error"])
        if r[0]["wrong_decisions"] == 8:
            raise ValueError("functional check failed at mid-point sizes: the comparator never produced the correct decision "
                             "(check polarity: inp>inn must give outp high; reset: clk low)")
    js = agent.call("Analyzer Agent", prompt, ["netlist", "design_parameters", "parameter_bounds"], chk)
    el = ce.parse(js["netlist"])
    bounds = {}
    for p in ce.placeholders(el):
        lo, hi = map(float, js["parameter_bounds"][p])
        a, b = ((0.4e-6, 20e-6) if p.startswith("VAL_W") else (0.18e-6, 1e-6))
        lo, hi = max(lo, a), min(hi, b)
        if not lo < hi:
            lo, hi = a, b
        bounds[p] = [lo, hi]
    return js, el, bounds


def sizer(agent, topo, bounds):
    prompt = f"""## Inputs
Design specifications: {SPEC_TXT}
Topology: {topo}
Parameters and bounds (metres): {json.dumps(bounds)}
Knowledge: {json.dumps(KB['design_specific_knowledge'])}

## Chain of thought
Step 1 (Set up optimization): choose an initial value (metres) inside the bounds for every parameter using comparator design
intuition (power/delay/offset trade-offs), and a CMA-ES step size sigma0 in (0.05, 0.5) in normalized log space.
The optimizer (CMA-ES with augmented-Lagrangian constraints, {BUDGET} simulations) then minimizes Power*Delay.

## Output JSON keys
"initial_values": object parameter -> number, "sigma0": number, "reasoning": string"""
    def chk(js):
        for p in bounds:
            float(js["initial_values"][p])
        float(js["sigma0"])
    return agent.call("Sizer Agent", prompt, ["initial_values", "sigma0", "reasoning"], chk)


def optimize(el, bounds, x0, sigma0, wd, log, seed):
    names = list(bounds)
    lo = np.log10([bounds[p][0] for p in names]); hi = np.log10([bounds[p][1] for p in names])
    to_u = lambda v: np.clip((np.log10([float(v[p]) for p in names]) - lo) / (hi - lo), 0.02, 0.98)
    to_v = lambda u: {p: float(10 ** (lo[i] + np.clip(u[i], 0, 1) * (hi[i] - lo[i]))) for i, p in enumerate(names)}
    cache = {}
    key = lambda u: tuple(np.round(u, 12))
    f = lambda u: (math.log10(max(cache[key(u)]["pd_fJ"], 1e-3)) if "error" not in cache[key(u)] else 5.0)
    g = lambda u: g_of(cache[key(u)])
    es = cma.CMAEvolutionStrategy(list(to_u(x0)), float(min(max(sigma0, 0.05), 0.5)),
                                  {"bounds": [0, 1], "popsize": POP, "seed": seed, "verbose": -9,
                                   "tolfun": 0, "tolx": 0, "tolstagnation": 0, "tolflatfitness": 0})
    cfun = cma.ConstrainedFitnessAL(f, g, find_feasible_first=True)
    evals, n, gen = [], 0, 0
    while n < BUDGET:
        X = es.ask()
        vals = [to_v(u) for u in X]
        res, dt = ce.evaluate(el, vals, wd, f"gen{gen:02d}", nmc=NMC, seed=seed + gen)
        for u, v, m in zip(X, vals, res):
            cache[key(u)] = m
            n += 1
            m["ncv"] = ncv(m)
            evals.append(dict(sim=n, params=v, metrics=m))
            log(f"  sim {n:3d}: " + ("ERROR " + m["error"][:150] if "error" in m else
                f"P={m['power_uW']:.1f}uW D={m['delay_ps']:.1f}ps Off={m['offset_mV']:.2f}mV wrong={m['wrong_decisions']} "
                f"PD={m['pd_fJ']:.3f}fJ NCV={m['ncv']:.3f}") + "  " + json.dumps({k: float(f'{x:.3g}') for k, x in v.items()}))
        es.tell(X, [cfun(u) for u in X])
        cfun.update(es)
        log(f"  generation {gen} done ({dt:.1f}s Spectre, nominal + {NMC}-sample MC, {len(X)} candidates)")
        gen += 1
    feas = [e for e in evals if e["metrics"]["ncv"] == 0]
    best = min(feas, key=lambda e: e["metrics"]["pd_fJ"]) if feas else min(evals, key=lambda e: (e["metrics"]["ncv"], e["metrics"].get("pd_fJ", 9e9)))
    return best, evals


def decider(agent, best):
    m = best["metrics"]
    prompt = f"""## Inputs
Design specifications: {SPEC_TXT}
Optimized design performance: Power={m.get('power_uW')} uW, Delay={m.get('delay_ps')} ps, Offset={m.get('offset_mV')} mV,
wrong decisions={m.get('wrong_decisions')}, Power*Delay={m.get('pd_fJ')} fJ.
NCV (normalized constraint violation) = {m['ncv']:.4f}.

## Chain of thought
Step 1 (Calculate design quality): check each constraint and give the FoM = -Power*Delay in fJ.
Step 2 (Final decision): state whether the design meets all specifications.

## Output JSON keys
"design_quality": string, "fom_fJ": number, "meets_all_specs": "Yes" or "No" """
    def chk(js):
        ok = str(js["meets_all_specs"]).lower().startswith("y")
        if ok != (m["ncv"] == 0):
            raise ValueError("meets_all_specs inconsistent with the constraint values; recheck each constraint")
    try:
        return agent.call("Decider Agent", prompt, ["design_quality", "fom_fJ", "meets_all_specs"], chk)
    except RuntimeError as ex:
        return {"override": str(ex)}


def run(rid):
    tag = f"COMP_run{rid:02d}"
    wd = os.path.join(ROOT, "runs", tag); os.makedirs(wd, exist_ok=True)
    log = Log(os.path.join(ROOT, "logs", tag + ".log"))
    Agent.stats = dict(calls=0, in_tok=0, out_tok=0, cost=0.0, retries=0, llm_s=0.0)
    agent = Agent(log, wd)
    seed = random.SystemRandom().randrange(1, 2**31)
    T0 = time.time()
    log(f"Atelier comparator run {tag}; spec {SPEC}; LLM {os.environ.get('ATELIER_MODEL', 'claude-opus-5-5')}; seed {seed}")
    log("=== Topology selection ===")
    sel = selector(agent)
    topo = sel["selected_topology"]
    log(f"Selected {topo}")
    log("=== Circuit analysis ===")
    js, el, bounds = analyzer(agent, topo, wd)
    log.block("Netlist", "\n".join(js["netlist"]))
    log.block("Bounds", bounds)
    log("=== Parameter tuning ===")
    cfg = sizer(agent, topo, bounds)
    log.block("Sizer configuration", cfg)
    best, evals = optimize(el, bounds, cfg["initial_values"], cfg["sigma0"], wd, log, seed)
    json.dump(evals, open(os.path.join(wd, "evals.json"), "w"))
    log.block("Optimized design", best)
    log("=== Design decision ===")
    dj = decider(agent, best)
    rt = (time.time() - T0) / 60
    m = best["metrics"]
    succ = int(m["ncv"] == 0)
    log(f"=== Final: success={succ} runtime={rt:.2f} min ===")
    log.block("LLM usage", Agent.stats)
    row = dict(run_id=rid, success=succ, topology=topo, power_uW=m.get("power_uW"), delay_ps=m.get("delay_ps"),
               offset_mV=m.get("offset_mV"), area_um2=m.get("area_um2"), fom_fJ=(-m["pd_fJ"] if succ else ""),
               pd_fJ_raw=m.get("pd_fJ"), ncv=m["ncv"], n_sims=len(evals), runtime_min=rt, llm_calls=Agent.stats["calls"],
               llm_retries=Agent.stats["retries"], seed=seed, started=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(T0)))
    json.dump(dict(summary=row, netlist=js["netlist"], best=best, selector=sel, decider=dj), open(os.path.join(wd, "state.json"), "w"), indent=1)
    import csv, fcntl
    path = os.path.join(ROOT, "results_comparator.csv")
    with open(path + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        new = not os.path.exists(path)
        with open(path, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in row.items()})
    log("DONE")
    return row


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--run", type=int, required=True)
    print(json.dumps(run(ap.parse_args().run)))
