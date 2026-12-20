#!/usr/bin/env python
"""Atelier re-implementation (Shen et al., IEEE TCAD 2026) for behavioral opamp design.

Five LLM agents (Claude Opus 5.5 via headless `claude -p`, fresh context per call):
Selector -> Analyzer -> Sizer (CMA-ES + augmented Lagrangian, 100 sims) -> Decider
-> [Modifier -> Analyzer -> Sizer -> Decider] x max_mod  -> final decision.

Usage: atelier.py --spec S-1 --mode 1 --run 1
"""
import argparse, csv, fcntl, json, math, os, random, re, subprocess, sys, time
import numpy as np
import cma

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import behav

ROOT = os.path.expanduser("~/atelier_repro")
KB = json.load(open(os.path.join(ROOT, "kb", "opamp_kb.json")))
MODEL = os.environ.get("ATELIER_MODEL", "claude-opus-5-5")
SIM_BUDGET = 100
POP = 10

# Table III of the paper
SPECS = {
    "S-1": dict(gain_dB=85, gbw_MHz=0.7, pm_deg=55, power_uW=250, offset_uV=3000, noise_nV=500, area_um2=250, CL_pF=10),
    "S-2": dict(gain_dB=110, gbw_MHz=0.7, pm_deg=55, power_uW=250, offset_uV=3000, noise_nV=500, area_um2=250, CL_pF=10),
    "S-3": dict(gain_dB=85, gbw_MHz=5, pm_deg=55, power_uW=250, offset_uV=3000, noise_nV=500, area_um2=250, CL_pF=10),
    "S-4": dict(gain_dB=85, gbw_MHz=0.7, pm_deg=55, power_uW=50, offset_uV=3000, noise_nV=500, area_um2=250, CL_pF=10),
    "S-5": dict(gain_dB=85, gbw_MHz=0.7, pm_deg=55, power_uW=250, offset_uV=3000, noise_nV=500, area_um2=250, CL_pF=1000),
}
# behavioral-level constraints (as in the paper's Fig. 7 design prompt)
CONS = [("gain_dB", ">"), ("gbw_MHz", ">"), ("pm_deg", ">"), ("power_uW", "<")]


def ncv(m, spec):
    s = 0.0
    for k, d in CONS:
        th, v = spec[k], m.get(k, 0.0)
        s += max((th - v) / th, 0.0) if d == ">" else max((v - th) / th, 0.0)
    return s


def spec_text(spec):
    return (f"Fixed load capacitor CL = {spec['CL_pF']} pF and load resistor RL = 1 MOhm, supply 1.8 V. "
            f"Ensure Gain > {spec['gain_dB']} dB, GBW > {spec['gbw_MHz']} MHz, PM > {spec['pm_deg']} degrees, "
            f"Power < {spec['power_uW']} uW. Once the constraints are satisfied, maximize FoM = GBW[MHz]*CL[pF]/Power[mW].")


# ====================================================================== logging
class Log:
    def __init__(self, path):
        self.f = open(path, "w")
        self.t0 = time.time()

    def __call__(self, *a):
        msg = " ".join(str(x) for x in a)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        self.f.write(f"[{stamp} +{time.time()-self.t0:7.1f}s] {msg}\n")
        self.f.flush()

    def block(self, title, obj):
        self(title + ":\n" + (obj if isinstance(obj, str) else json.dumps(obj, indent=2)))


# ====================================================================== LLM
class Agent:
    """One LLM call per execution, JSON output with format check and self-reflection."""
    stats = dict(calls=0, in_tok=0, out_tok=0, cost=0.0, retries=0, llm_s=0.0)

    def __init__(self, log, cwd):
        self.log, self.cwd = log, cwd

    def call(self, role, prompt, keys, check=None, max_tries=3):
        sysmsg = (f"You are the {role} of Atelier, an LLM-based multi-agent analog circuit design framework. "
                  "Follow the chain of thought in the prompt step by step. Respond with ONE JSON object only "
                  "(no markdown fences, no text outside the JSON) using exactly the required keys.")
        msg = prompt
        for t in range(max_tries):
            t0 = time.time()
            r = subprocess.run(["claude", "-p", "--model", MODEL, "--tools", "", "--system-prompt", sysmsg,
                                "--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands",
                                "--output-format", "json"], input=msg, capture_output=True, text=True,
                               cwd=self.cwd, timeout=600)
            dt = time.time() - t0
            Agent.stats["calls"] += 1
            Agent.stats["llm_s"] += dt
            try:
                env = json.loads(r.stdout)
                u = env.get("usage", {})
                Agent.stats["in_tok"] += u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                Agent.stats["out_tok"] += u.get("output_tokens", 0)
                Agent.stats["cost"] += env.get("total_cost_usd", 0.0)
                text = env.get("result", "")
            except Exception:
                text = r.stdout
            self.log(f"{role} LLM call {t+1} ({dt:.1f}s)")
            self.log.block(f"{role} raw response", text)
            err = None
            try:
                js = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
                miss = [k for k in keys if k not in js]
                if miss:
                    raise ValueError(f"missing keys {miss}")
                if check:
                    check(js)
                return js
            except Exception as ex:
                err = str(ex)
            Agent.stats["retries"] += 1
            self.log(f"{role} self-reflection: output rejected ({err}); re-running")
            msg = (prompt + "\n\n### Self-reflection\nYour previous response was rejected by the format/consistency "
                   f"check with this error:\n{err}\nPrevious response:\n{text[:3000]}\nFix the problem and answer again "
                   "with one JSON object.")
        raise RuntimeError(f"{role}: no valid response after {max_tries} tries ({err})")


# ====================================================================== agents
def selector(agent, spec):
    kb = {k: v["description"] for k, v in KB["topology_selection"].items()}
    prompt = f"""## Inputs
Design specifications: {spec_text(spec)}

## Knowledge (retrieved from the knowledge base: topology selection)
{json.dumps(kb, indent=1)}

## Chain of thought
Step 1 (Classify spec values): classify each specification (load capacitance, Gain, GBW, PM, Power) qualitatively as small/medium/large or loose/moderate/strict.
Step 2 (Select a topology): using the knowledge, select the most suitable topology name from the knowledge base and give reasons.

## Output JSON keys
"qualitative_spec_values": string, "selected_topology": one of {list(kb)}, "reasons": string"""
    def chk(js):
        if js["selected_topology"] not in kb:
            raise ValueError(f"selected_topology must be one of {list(kb)}")
    return agent.call("Selector Agent", prompt, ["qualitative_spec_values", "selected_topology", "reasons"], chk)


def structure_text(paths):
    return ("Main stages: S1 vin->v1 (-), S2 v1->v2 (+), S3 v2->vout (-). Compensation paths: " +
            ", ".join(paths))


def analyzer(agent, structure, spec, workdir):
    kbn = KB["netlist_generation"]
    kbp = KB["design_specific_knowledge"]
    prompt = f"""## Inputs
Design structure: {structure_text(structure)}
Path notation: {json.dumps(KB['conventions']['path_types'])}
Load capacitance CL = {spec['CL_pF']} pF.

## Knowledge (retrieved: netlist generation)
{json.dumps(kbn, indent=1)}

## Knowledge (retrieved: design-specific parameter ranges)
{json.dumps({k: kbp[k] for k in ('gm', 'A', 'C', 'R')}, indent=1)}

## Chain of thought
Step 1 (Convert to netlist): write the Spectre netlist lines for the three main stages (with their parasitics) and every compensation path of the design structure.
Step 2 (Identify parameters): list every VAL_ placeholder used in the netlist.
Step 3 (Determine parameter bounds): give [lower, upper] bounds for every parameter, inside the ranges of the knowledge.

## Output JSON keys
"netlist": list of netlist lines (strings), "design_parameters": list of placeholder names, "parameter_bounds": object mapping each placeholder to [lower, upper] numbers"""
    want = set(structure)

    def chk(js):
        el = behav.parse_netlist(js["netlist"])
        got = behav.derive_paths(el)
        if got != want:
            raise ValueError(f"netlist implements paths {sorted(got)} but the design structure is {sorted(want)}")
        ph = behav.placeholders(el)
        b = js["parameter_bounds"]
        miss = [p for p in ph if p not in b]
        if miss:
            raise ValueError(f"no bounds for {miss}")
        for p in ph:
            lo, hi = float(b[p][0]), float(b[p][1])
            if not (0 < lo < hi):
                raise ValueError(f"bad bounds for {p}: {b[p]}")
        # smoke test: one simulation at the geometric mid-point (not counted in budget)
        mid = {p: math.sqrt(float(b[p][0]) * float(b[p][1])) for p in ph}
        m, _ = behav.evaluate_batch(el, [mid], spec["CL_pF"], workdir, f"syntax_{int(time.time()*1000)}")
        if "error" in m[0]:
            raise ValueError("Spectre could not simulate the netlist: " + m[0]["error"])
    js = agent.call("Analyzer Agent", prompt, ["netlist", "design_parameters", "parameter_bounds"], chk)
    # clip bounds to the KB ranges (design-specific knowledge is authoritative)
    rng = {"VAL_G": (1e-6, 1e-2), "VAL_A": (10, 300), "VAL_R": (100, 1e6),
           "VAL_C": (1e-13, 1e-10 if spec["CL_pF"] >= 100 else 5e-12)}
    el = behav.parse_netlist(js["netlist"])
    bounds = {}
    for p in behav.placeholders(el):
        lo, hi = map(float, js["parameter_bounds"][p])
        for pre, (a, b) in rng.items():
            if p.startswith(pre):
                lo, hi = max(lo, a), min(hi, b)
        if not lo < hi:
            lo, hi = rng.get(p[:5], (lo, lo * 10))
        bounds[p] = [lo, hi]
    return js, el, bounds


def sizer_setup(agent, structure, spec, bounds, history):
    prev = ""
    if history:
        b = history[-1]
        prev = f"Previous design ({b['label']}): parameters {json.dumps(b['params'])}, performance {json.dumps(b['metrics'])}."
    prompt = f"""## Inputs
Design specifications: {spec_text(spec)}
Design structure: {structure_text(structure)}
Design parameters and bounds: {json.dumps(bounds)}
{prev}
Knowledge (design-specific): {json.dumps(KB['design_specific_knowledge'])}

## Chain of thought
Step 1 (Set up optimization): choose a good initial value inside the bounds for every parameter (use analog design intuition, e.g. GBW ~ gm1/(2*pi*C1), non-dominant poles above GBW, power budget), and an initial CMA-ES step size sigma0 in (0.05, 0.5) in normalized log-parameter space.
The optimizer (CMA-ES with augmented-Lagrangian constraint handling, {SIM_BUDGET} simulations) then maximizes FoM subject to the constraints.

## Output JSON keys
"initial_values": object mapping each parameter to a number, "sigma0": number, "reasoning": string"""
    def chk(js):
        iv = js["initial_values"]
        miss = [p for p in bounds if p not in iv]
        if miss:
            raise ValueError(f"initial values missing for {miss}")
        for p in bounds:
            float(iv[p])
        float(js["sigma0"])
    return agent.call("Sizer Agent", prompt, ["initial_values", "sigma0", "reasoning"], chk)


def optimize(el, bounds, x0vals, sigma0, spec, workdir, log, seed):
    names = list(bounds)
    lo = np.log10([bounds[p][0] for p in names])
    hi = np.log10([bounds[p][1] for p in names])
    to_u = lambda vals: np.clip((np.log10([max(float(vals[p]), 1e-30) for p in names]) - lo) / (hi - lo), 0.02, 0.98)
    to_v = lambda u: {p: float(10 ** (lo[i] + np.clip(u[i], 0, 1) * (hi[i] - lo[i]))) for i, p in enumerate(names)}
    cache = {}

    def f(u):
        m = cache[tuple(np.round(u, 12))]
        return -math.log10(max(m.get("fom", 0.0), 1e-3)) if "error" not in m else 10.0

    def g(u):
        m = cache[tuple(np.round(u, 12))]
        if "error" in m:
            return [1.0] * len(CONS)
        out = []
        for k, d in CONS:
            th, v = spec[k], m.get(k, 0.0)
            out.append((th - v) / th if d == ">" else (v - th) / th)
        return out

    sig = float(min(max(sigma0, 0.05), 0.5))
    es = cma.CMAEvolutionStrategy(list(to_u(x0vals)), sig,
                                  {"bounds": [0, 1], "popsize": POP, "seed": seed, "verbose": -9,
                                   "tolfun": 0, "tolx": 0, "tolstagnation": 0, "tolflatfitness": 0})
    cfun = cma.ConstrainedFitnessAL(f, g, find_feasible_first=True)
    evals, nsim, gen = [], 0, 0
    while nsim < SIM_BUDGET:
        X = es.ask()
        vals = [to_v(u) for u in X]
        res, dt = behav.evaluate_batch(el, vals, spec["CL_pF"], workdir, f"gen{gen:02d}")
        for u, v, m in zip(X, vals, res):
            cache[tuple(np.round(u, 12))] = m
            nsim += 1
            m["ncv"] = ncv(m, spec) if "error" not in m else 99.0
            evals.append(dict(sim=nsim, params=v, metrics=m))
            log(f"  sim {nsim:3d}: " + ("ERROR " + m["error"][:120] if "error" in m else
                f"Gain={m['gain_dB']:.1f}dB GBW={m['gbw_MHz']:.3f}MHz PM={m['pm_deg']:.1f} P={m['power_uW']:.1f}uW "
                f"FoM={m['fom']:.1f} NCV={m['ncv']:.3f}") + "  " + json.dumps({k: float(f'{x:.4g}') for k, x in v.items()}))
        es.tell(X, [cfun(u) for u in X])
        cfun.update(es)
        log(f"  generation {gen} done ({dt:.2f}s Spectre for {len(X)} candidates)")
        gen += 1
    feas = [e for e in evals if e["metrics"].get("ncv", 99) == 0]
    if feas:
        best = max(feas, key=lambda e: e["metrics"]["fom"])
    else:
        best = min(evals, key=lambda e: (e["metrics"].get("ncv", 99), -e["metrics"].get("fom", 0)))
    return best, evals


def decider(agent, designs, spec):
    tab = [dict(id=d["id"], label=d["label"], structure=d["structure"],
                metrics={k: round(d["metrics"][k], 4) for k in ("gain_dB", "gbw_MHz", "pm_deg", "power_uW", "fom")},
                ncv=round(d["metrics"]["ncv"], 4)) for d in designs]
    rule_best = min(designs, key=lambda d: (round(d["metrics"]["ncv"], 6), -d["metrics"]["fom"]))
    current = designs[-1]
    prompt = f"""## Inputs
Design specifications: {spec_text(spec)}
Optimized designs so far (the last one is the newly optimized design, id {current['id']}):
{json.dumps(tab, indent=1)}

## Knowledge
Normalized constraint violation NCV = sum over constraints of max((spec - value)/spec, 0) (for Power: max((value - spec)/spec, 0)). The design with the lowest NCV is optimal; if several designs share the lowest NCV, the one with the highest FoM is optimal.

## Chain of thought
Step 1 (Calculate design quality): state constraints satisfaction, NCV and FoM of the newly optimized design.
Step 2 (Compare designs): compare it with all previous designs and identify the current best design id.
Step 3 (Backtrack design state): if the current best design is not the newly optimized design, backtracking is required.

## Output JSON keys
"design_quality": string, "design_comparison": string, "current_best_design_id": integer, "backtracking": "Yes" or "No" """
    def chk(js):
        if int(js["current_best_design_id"]) != rule_best["id"]:
            raise ValueError(f"current_best_design_id {js['current_best_design_id']} is inconsistent with the NCV/FoM rule; recompute carefully")
        bt = str(js["backtracking"]).lower().startswith("y")
        if bt != (rule_best["id"] != current["id"]):
            raise ValueError("backtracking decision inconsistent with the chosen best design")
    try:
        js = agent.call("Decider Agent", prompt, ["design_quality", "design_comparison", "current_best_design_id", "backtracking"], chk)
        return [d for d in designs if d["id"] == int(js["current_best_design_id"])][0], js
    except RuntimeError as ex:
        agent.log(f"Decider failed self-reflection ({ex}); applying the NCV rule directly")
        return rule_best, {"override": True}


def modifier(agent, best, spec, tried):
    cands = [p for p in KB["allowed_modification_paths"] if p not in best["structure"] and p not in tried]
    kbm = {k: v for k, v in KB["topology_modification"].items()}
    prompt = f"""## Inputs
Design specifications: {spec_text(spec)}
Current best design structure: {structure_text(best['structure'])}
Current best performance: {json.dumps({k: round(best['metrics'][k], 4) for k in ('gain_dB', 'gbw_MHz', 'pm_deg', 'power_uW', 'fom')})}
Candidate compensation paths (not yet in the structure and not tried before): {cands}

## Knowledge (retrieved: topology modification)
{json.dumps(kbm, indent=1)}
Rule: {KB['modification_rule']}

## Chain of thought
Step 1 (Compare metrics): compare each performance metric with its specification. If some constraints are violated, target those metrics; otherwise target improving FoM.
Step 2 (Select a compensation path): select ONE candidate path that best improves the targeted metrics, with reasons.
Step 3 (Update structure): describe the new design structure (apply the rule: a path between the same two nodes is removed first).

## Output JSON keys
"metric_comparison": string, "metrics_to_improve": list of strings, "selected_path": one of the candidate paths (exact string), "reasons": string, "design_structure": string"""
    def chk(js):
        if js["selected_path"] not in cands:
            raise ValueError(f"selected_path must be exactly one of {cands}")
    js = agent.call("Modifier Agent", prompt, ["metric_comparison", "metrics_to_improve", "selected_path", "reasons", "design_structure"], chk)
    new = apply_path(best["structure"], js["selected_path"])
    return js, new


def nodes_of(path):
    m = re.match(r"(\w+)\((.*)\)", path)
    t, a = m.group(1), m.group(2)
    if t == "GM":
        a, b = re.match(r"(\w+)->(\w+)", a).groups()
        return t, (a, b)
    if t == "DFC":
        return t, ("v2", "vd")
    a, b = a.split(",")
    return t, (a, b)


def apply_path(structure, path):
    t, nn = nodes_of(path)
    new = []
    for p in structure:
        t2, n2 = nodes_of(p)
        same_pair = set(n2) == set(nn) and ((t in ("C", "RC") and t2 in ("C", "RC")) or (t == t2 == "GM") or (t == t2 == "DFC"))
        if not same_pair:
            new.append(p)
    new.append(path)
    return new


# ====================================================================== flow
def run(spec_name, mode, run_id, tag=None):
    spec = SPECS[spec_name]
    tag = tag or f"{spec_name}_A{mode}_run{run_id:02d}"
    wd = os.path.join(ROOT, "runs", tag)
    os.makedirs(wd, exist_ok=True)
    log = Log(os.path.join(ROOT, "logs", tag + ".log"))
    Agent.stats = dict(calls=0, in_tok=0, out_tok=0, cost=0.0, retries=0, llm_s=0.0)
    agent = Agent(log, wd)
    seed = random.SystemRandom().randrange(1, 2**31)
    T0 = time.time()
    log(f"Atelier run {tag}: spec {spec_name} {json.dumps(spec)}, mode Atelier-{mode} (max {mode} modification(s)), LLM {MODEL}, CMA-ES seed {seed}")
    log("Design prompt: " + spec_text(spec))
    designs, tried, nsim_total = [], [], 0

    def design_round(structure, label, idx):
        nonlocal nsim_total
        log(f"=== Circuit analysis ({label}) ===")
        js, el, bounds = analyzer(agent, structure, spec, wd)
        log.block("Netlist", "\n".join(js["netlist"]))
        log.block("Parameter bounds", bounds)
        log(f"=== Parameter tuning ({label}) ===")
        cfg = sizer_setup(agent, structure, spec, bounds, designs)
        log.block("Sizer configuration", cfg)
        wdr = os.path.join(wd, f"d{idx}")
        best, evals = optimize(el, bounds, cfg["initial_values"], cfg["sigma0"], spec, wdr, log, seed + idx)
        nsim_total += len(evals)
        d = dict(id=idx, label=label, structure=list(structure), netlist=js["netlist"], params=best["params"],
                 metrics=best["metrics"], sims=len(evals))
        log.block(f"Optimized design {idx}", {"params": best["params"], "metrics": best["metrics"]})
        with open(os.path.join(wd, f"d{idx}_evals.json"), "w") as fh:
            json.dump(evals, fh)
        designs.append(d)
        log("=== Design decision ===")
        cur, djs = decider(agent, designs, spec)
        log(f"Decider: current best design = {cur['id']} ({cur['label']}), backtracking = {cur['id'] != idx}")
        return cur

    # 1 topology selection
    log("=== Topology selection ===")
    sel = selector(agent, spec)
    topo = sel["selected_topology"]
    structure = list(KB["topology_selection"][topo]["structure"])
    log(f"Selected topology {topo}; structure {structure}")
    best = design_round(structure, topo, 0)
    trajectory = [dict(step=0, label=topo, structure=structure, metrics=designs[0]["metrics"], accepted=True)]
    for mi in range(1, mode + 1):
        log(f"=== Topology modification {mi}/{mode} ===")
        mjs, new_struct = modifier(agent, best, spec, tried)
        tried.append(mjs["selected_path"])
        log(f"Modifier selected {mjs['selected_path']} for {mjs['metrics_to_improve']}; new structure {new_struct}")
        label = f"{best['label']} + {mjs['selected_path']}"
        prev_best = best
        best = design_round(new_struct, label, mi)
        trajectory.append(dict(step=mi, label=label, structure=new_struct, metrics=designs[-1]["metrics"],
                               parent=prev_best["id"], accepted=(best["id"] == mi), path=mjs["selected_path"],
                               reasons=mjs["reasons"]))
    runtime = (time.time() - T0) / 60
    m = best["metrics"]
    success = m["ncv"] == 0
    log(f"=== Final decision: design {best['id']} ({best['label']}) success={success} runtime={runtime:.2f} min ===")
    el = behav.parse_netlist(best["netlist"])
    cl = behav.closed_loop_check(el, best["params"], spec["CL_pF"], max(m["gbw_MHz"], 1e-3), wd, "final_cl")
    log.block("Post-check: unity-gain follower step (not counted in budget)", cl)
    log.block("LLM usage", Agent.stats)
    summary = dict(spec=spec_name, mode=mode, run_id=run_id, success=int(success), topology=best["label"],
                   structure=" ; ".join(best["structure"]), gain_dB=m["gain_dB"], gbw_MHz=m["gbw_MHz"],
                   pm_deg=m["pm_deg"], power_uW=m["power_uW"], offset_uV="transistor-level only",
                   noise_nV_white_est=m["noise_nV"], area_um2="transistor-level only", fom=m["fom"] if success else "",
                   fom_raw=m["fom"], ncv=m["ncv"], n_sims=nsim_total, runtime_min=runtime, llm_calls=Agent.stats["calls"],
                   llm_retries=Agent.stats["retries"], llm_time_min=Agent.stats["llm_s"] / 60,
                   llm_in_tokens=Agent.stats["in_tok"], llm_out_tokens=Agent.stats["out_tok"],
                   cl_follower_stable=cl.get("stable"), seed=seed, model=MODEL,
                   started=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(T0)))
    json.dump(dict(summary=summary, designs=designs, trajectory=trajectory, selector=sel), open(os.path.join(wd, "state.json"), "w"), indent=1)
    append_csv(summary)
    log("DONE")
    return summary


def append_csv(row):
    path = os.path.join(ROOT, "results.csv")
    with open(path + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        new = not os.path.exists(path)
        with open(path, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in row.items()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--mode", type=int, required=True)
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("--tag")
    a = ap.parse_args()
    s = run(a.spec, a.mode, a.run, a.tag)
    print(json.dumps(s))
