#!/usr/bin/env python
"""Build D3_RESULTS.md from results.csv (Atelier-1/-3, 10 runs per case), results_baselines.csv (llm_direct, cmaes_only,
3 seeds per case), gateway_eval.csv (if present) and logs/baselines_failures.csv. Every number comes from those files."""
import csv, os, statistics as st
ROOT = os.path.expanduser("~/atelier_repro")
SPECS = ["S-1", "S-2", "S-3", "S-4", "S-5"]


def rd(p):
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


rows = []
for r in rd(os.path.join(ROOT, "results.csv")):
    if r["topology"].startswith("RUN FAILED"):
        continue
    r["method"] = f"atelier_{r['mode']}"          # atelier_1 / atelier_3
    rows.append(r)
rows += rd(os.path.join(ROOT, "results_baselines.csv"))
NAMES = {"atelier_1": "Atelier-1 (agents + CMA-ES, 200 sims max)", "atelier_3": "Atelier-3 (agents + CMA-ES, 400 sims max)",
         "llm_direct": "LLM-direct sizing (<=20 sims)", "cmaes_only": "CMA-ES only, NMCF (200 sims, no LLM)"}
ORDER = ["llm_direct", "cmaes_only", "atelier_1", "atelier_3"]


def ms(v, d=1):
    v = [x for x in v if x is not None]
    if not v:
        return "n/a"
    return f"{st.mean(v):.{d}f} +/- {st.pstdev(v) if len(v) > 1 else 0.0:.{d}f}" if len(v) > 1 else f"{v[0]:.{d}f}"


def cell(rs):
    n = len(rs)
    ok = [r for r in rs if r["success"] in ("1", 1)]
    return dict(n=n, ok=len(ok), fom=ms([f(r["fom"]) for r in ok], 0), t=ms([f(r["runtime_min"]) for r in rs], 2),
                sims=ms([f(r["n_sims"]) for r in rs], 0), tin=st.mean([f(r["llm_in_tokens"]) or 0 for r in rs]) if rs else 0,
                tout=st.mean([f(r["llm_out_tokens"]) or 0 for r in rs]) if rs else 0,
                calls=st.mean([f(r["llm_calls"]) or 0 for r in rs]) if rs else 0)


L = []
w = L.append
w("# Deliverable 3: baselines and ablation on the same behavioral benchmark\n")
w("All numbers are computed by `scripts/make_d3_results.py` from `results.csv`, `results_baselines.csv`, `gateway_eval.csv` and the failure logs. "
  "Same spec sets (Table III), same behavioral model (`scripts/behav.py`), same success rule (Gain, GBW, PM, Power met and closed-loop "
  "follower stable), same FoM = GBW[MHz]*CL[pF]/Power[mW]. LLM: `claude-opus-5-5` through `claude -p` for every LLM method. "
  "llm_direct and cmaes_only: 3 seeds per spec (seeds 1-3; for llm_direct the seed only labels the run because the LLM cannot be seeded). "
  "Atelier-1/-3: the 10 independent runs per spec of the main campaign (random CMA-ES seeds).\n")
w("FoM is the mean +/- sd over the *successful* runs only (as in the paper's Table IV); runtime is the mean +/- sd over all runs of the cell; "
  "`sims` = simulations per run; tokens are per run (input incl. cache / output).\n")
w("## 1. Per method and spec\n")
w("| Spec | Method | Success | FoM mean +/- sd (successful runs) | Runtime (min) | Sims / run | LLM calls / run | Tokens in / out per run |")
w("|---|---|---|---|---|---|---|---|")
for s in SPECS:
    for m in ORDER:
        rs = [r for r in rows if r["spec"] == s and r["method"] == m]
        if not rs:
            w(f"| {s} | {NAMES[m]} | not run | | | | | |")
            continue
        c = cell(rs)
        w(f"| {s} | {NAMES[m]} | {c['ok']}/{c['n']} | {c['fom']} | {c['t']} | {c['sims']} | {c['calls']:.1f} | {c['tin']:.0f} / {c['tout']:.0f} |")
w("")
w("## 2. Cost summary (all specs pooled)\n")
w("| Method | Runs | Success | Avg runtime (min) | Avg sims | Avg LLM calls | Avg tokens in / out | Tokens (in+out) per successful run |")
w("|---|---|---|---|---|---|---|---|")
for m in ORDER:
    rs = [r for r in rows if r["method"] == m]
    if not rs:
        continue
    c = cell(rs)
    tot = sum((f(r["llm_in_tokens"]) or 0) + (f(r["llm_out_tokens"]) or 0) for r in rs)
    per = f"{tot / c['ok']:.0f}" if c["ok"] else "n/a (no success)"
    w(f"| {NAMES[m]} | {c['n']} | {c['ok']}/{c['n']} | {ms([f(r['runtime_min']) for r in rs], 2)} | {ms([f(r['n_sims']) for r in rs], 0)} | "
      f"{c['calls']:.1f} | {c['tin']:.0f} / {c['tout']:.0f} | {per} |")
w("")
w("Note on llm_direct: the protocol stops as soon as every constraint is met, so its FoM is the FoM of the *first feasible design*, "
  "not an optimized one; the optimizer-based methods keep maximizing FoM until their budget ends. Success rate and cost are directly "
  "comparable, FoM is not.\n")

# ---- gateway
g = rd(os.path.join(ROOT, "gateway_eval.csv"))
w("## 3. PDK gateway efficiency test (E3)\n")
if g:
    keys = list(g[0].keys())
    w("| " + " | ".join(keys) + " |"); w("|" + "---|" * len(keys))
    for r in g:
        w("| " + " | ".join(str(r[k]) for k in keys) + " |")
    w("")
else:
    w("Not run (see section 4).\n")

# ---- failures
w("## 4. Things that failed or could not be done\n")
fl = rd(os.path.join(ROOT, "logs", "baselines_failures.csv"))
if fl:
    for r in fl:
        w(f"- {r['time']} {r['method']} {r['spec']} seed {r['seed']}: {r['error']}")
else:
    w("- No baseline run failed (no row in `logs/baselines_failures.csv`).")
extra = os.path.join(ROOT, "D3_NOTES.md")
if os.path.exists(extra):
    w("")
    w(open(extra).read())
open(os.path.join(ROOT, "D3_RESULTS.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
