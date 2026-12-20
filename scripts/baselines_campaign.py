#!/usr/bin/env python
"""E1 + E2 campaign: methods cmaes_only (no LLM) and llm_direct, specs S-1..S-5, seeds 1..3, 2 workers.
Runs that already have runs/<tag>/state.json are skipped, so the campaign can be restarted.
If the LLM is unavailable (usage limit) the campaign stops, no failed row goes into results_baselines.csv, and the
failure is written to logs/baselines_failures.csv (resume later with the same command)."""
import csv, os, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SPECS = ["S-1", "S-2", "S-3", "S-4", "S-5"]
SEEDS = [1, 2, 3]
METHODS = ["cmaes_only", "llm_direct"]
ROOT = os.path.expanduser("~/atelier_repro")
ABORT = os.path.join(ROOT, "runs", "_baselines_abort")


def record_failure(method, spec, seed, err):
    p = os.path.join(ROOT, "logs", "baselines_failures.csv")
    new = not os.path.exists(p)
    with open(p, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "method", "spec", "seed", "error"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), method, spec, seed, err[:300].replace("\n", " ")])


def job(args):
    method, spec, seed = args
    import baselines
    tag = baselines.tag_of(method, spec, seed)
    if os.path.exists(os.path.join(ROOT, "runs", tag, "state.json")):
        return tag + " (already done)"
    if os.path.exists(ABORT):
        return tag + " (skipped: campaign aborted)"
    try:
        s = baselines.run(method, spec, seed)
        return f"{tag} success={s['success']} fom={s['fom_raw'] if s['fom_raw'] != '' else float('nan'):.1f} sims={s['n_sims']} t={s['runtime_min']:.2f}min"
    except Exception as ex:
        limit = isinstance(ex, baselines.UsageLimit) or (method == "llm_direct" and baselines.limit_hit())
        record_failure(method, spec, seed, ("USAGE LIMIT: " if limit else "") + repr(ex))
        with open(os.path.join(ROOT, "logs", tag + ".log"), "a") as f:
            f.write("RUN FAILED\n" + traceback.format_exc())
        if limit:
            open(ABORT, "w").write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + tag + "\n")
        return f"{tag} FAILED ({'usage limit, campaign aborted' if limit else repr(ex)[:150]})"


if __name__ == "__main__":
    methods = sys.argv[1].split(",") if len(sys.argv) > 1 else METHODS
    jobs = [(m, s, k) for m in methods for k in SEEDS for s in SPECS]
    with ProcessPoolExecutor(2) as ex:
        for msg in ex.map(job, jobs):
            print(time.strftime("%H:%M:%S"), msg, flush=True)
