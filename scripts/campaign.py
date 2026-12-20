#!/usr/bin/env python
"""Run the whole Table-IV campaign with 2 workers (each run is independent, fresh LLM contexts).
Order follows the priorities: S-1/A1, S-4/A1, S-1/A3, S-4/A3, then S-2, S-3, S-5."""
import json, os, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ORDER = [("S-1", 1), ("S-4", 1), ("S-1", 3), ("S-4", 3), ("S-2", 1), ("S-3", 1), ("S-5", 1), ("S-2", 3), ("S-3", 3), ("S-5", 3)]
NRUN = 10

def job(args):
    spec, mode, rid = args
    import atelier
    tag = f"{spec}_A{mode}_run{rid:02d}"
    if os.path.exists(os.path.join(atelier.ROOT, "runs", tag, "state.json")):
        return tag + " (already done)"
    try:
        s = atelier.run(spec, mode, rid)
        return f"{tag} success={s['success']} fom={s['fom_raw']:.1f} t={s['runtime_min']:.2f}min"
    except Exception as ex:
        atelier.append_csv(dict(spec=spec, mode=mode, run_id=rid, success=0, topology="RUN FAILED: " + str(ex)[:200]))
        with open(os.path.join(atelier.ROOT, "logs", tag + ".log"), "a") as f:
            f.write("RUN FAILED\n" + traceback.format_exc())
        return f"{tag} FAILED {ex}"

if __name__ == "__main__":
    jobs = [(s, m, r) for s, m in ORDER for r in range(1, NRUN + 1)]
    if len(sys.argv) > 1:
        sel = sys.argv[1].split(",")
        jobs = [j for j in jobs if f"{j[0]}_A{j[1]}" in sel]
    with ProcessPoolExecutor(2) as ex:
        for msg in ex.map(job, jobs):
            print(time.strftime("%H:%M:%S"), msg, flush=True)
