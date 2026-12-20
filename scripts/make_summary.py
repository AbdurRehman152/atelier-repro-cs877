#!/usr/bin/env python
"""Aggregate results.csv -> tables (markdown/csv) and figures. Uses only our own run data + the paper's
Table IV numbers (typed in from the paper for comparison)."""
import csv, json, os, math
from collections import defaultdict
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.expanduser("~/atelier_repro")
FIG = os.path.join(ROOT, "figures")
os.makedirs(FIG, exist_ok=True)

# Paper Table IV (Atelier-1 / Atelier-3): (successes, avg FoM, avg time [min])
PAPER = {
    ("S-1", 1): (10, 597.5, 3.03), ("S-2", 1): (10, 335.5, 3.05), ("S-3", 1): (10, 680.1, 3.29),
    ("S-4", 1): (8, 650.6, 3.17), ("S-5", 1): (8, 21367.6, 3.39),
    ("S-1", 3): (10, 677.5, 5.94), ("S-2", 3): (10, 664.3, 6.00), ("S-3", 3): (10, 830.2, 5.58),
    ("S-4", 3): (10, 850.9, 5.89), ("S-5", 3): (10, 24133.5, 6.82),
}
BLUE, ORANGE = "#2a78d6", "#eb6834"         # reference categorical slots 1, 2 (dataviz skill palette)
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"


def load():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "results.csv"))))
    g = defaultdict(list)
    for r in rows:
        g[(r["spec"], int(r["mode"]))].append(r)
    return rows, g


def stats(rs):
    n = len(rs)
    succ = [r for r in rs if r["success"] == "1"]
    fom = [float(r["fom"]) for r in succ]
    t = [float(r["runtime_min"]) for r in rs if r.get("runtime_min")]
    return dict(n=n, succ=len(succ), rate=len(succ) / n if n else float("nan"),
                fom=np.mean(fom) if fom else float("nan"), fom_med=np.median(fom) if fom else float("nan"),
                fom_std=np.std(fom, ddof=1) if len(fom) > 1 else float("nan"),
                fom_min=min(fom) if fom else float("nan"), fom_max=max(fom) if fom else float("nan"),
                time=np.mean(t) if t else float("nan"), time_std=np.std(t, ddof=1) if len(t) > 1 else float("nan"),
                sims=np.mean([int(r["n_sims"]) for r in rs if r.get("n_sims")]) if rs else float("nan"))


def gap(mine, paper):
    if any(map(lambda x: x is None or (isinstance(x, float) and math.isnan(x)), (mine, paper))):
        return "n/a"
    d = mine - paper
    return f"{d:+.2f} ({100*d/paper:+.1f} %)"


def table(g):
    lines = ["| Spec | Mode | Runs | Success (paper) | Success (ours) | Gap | Avg FoM (paper) | Avg FoM (ours) | Gap | Avg time min (paper) | Avg time min (ours) | Gap |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    out = []
    for mode in (1, 3):
        for s in ("S-1", "S-2", "S-3", "S-4", "S-5"):
            if (s, mode) not in g:
                continue
            st = stats(g[(s, mode)])
            ps, pf, pt = PAPER[(s, mode)]
            lines.append(f"| {s} | Atelier-{mode} | {st['n']} | {ps}/10 | {st['succ']}/{st['n']} | {gap(st['rate']*10, ps)} | {pf:.1f} | "
                         f"{st['fom']:.1f} (median {st['fom_med']:.0f}, sd {st['fom_std']:.0f}) | {gap(st['fom'], pf)} | {pt:.2f} | "
                         f"{st['time']:.2f} | {gap(st['time'], pt)} |")
            out.append(dict(spec=s, mode=mode, runs=st["n"], paper_success=ps, our_success=st["succ"], paper_fom=pf,
                            our_fom_mean=st["fom"], our_fom_median=st["fom_med"], our_fom_sd=st["fom_std"],
                            paper_time=pt, our_time_mean=st["time"], our_time_sd=st["time_std"]))
    return "\n".join(lines), out


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def bar_figure(agg):
    keys = [(a["spec"], a["mode"]) for a in agg]
    labels = [f"{s}\nA-{m}" for s, m in keys]
    x = np.arange(len(keys)); w = 0.38
    metrics = [("Success rate (out of 10)", "paper_success", lambda a: a["our_success"] * 10 / a["runs"]),
               ("Average FoM of successful runs\n(MHz·pF/mW, log scale)", "paper_fom", lambda a: a["our_fom_mean"]),
               ("Average runtime per run (min)", "paper_time", lambda a: a["our_time_mean"])]
    fig, axes = plt.subplots(3, 1, figsize=(10, 9.5), constrained_layout=True)
    for ax, (title, pk, mf) in zip(axes, metrics):
        pv = [a[pk] for a in agg]; mv = [mf(a) for a in agg]
        ax.bar(x - w / 2 - 0.01, pv, w, color=ORANGE, label="Paper (Table IV)", zorder=3)
        ax.bar(x + w / 2 + 0.01, mv, w, color=BLUE, label="This reproduction", zorder=3)
        ax.set_title(title, loc="left", fontsize=11, color=INK)
        ax.set_xticks(x, labels)
        if "FoM" in title:
            ax.set_yscale("log")
        style(ax)
    axes[0].legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 1.32), ncol=2, fontsize=9)
    fig.savefig(os.path.join(FIG, "paper_vs_ours.png"), dpi=180)
    fig.savefig(os.path.join(FIG, "paper_vs_ours.pdf"))


def trajectory_figure(rows):
    """Best successful Atelier-3 run (highest FoM; S-4 preferred as in the paper's Fig. 6)."""
    cands = [r for r in rows if r["success"] == "1" and r["mode"] == "3"]
    if not cands:
        cands = [r for r in rows if r["success"] == "1"]
    s4 = [r for r in cands if r["spec"] == "S-4"]
    best = max(s4 or cands, key=lambda r: float(r["fom"]))
    tag = f"{best['spec']}_A{best['mode']}_run{int(best['run_id']):02d}"
    st = json.load(open(os.path.join(ROOT, "runs", tag, "state.json")))
    traj = st["trajectory"]
    fig, ax = plt.subplots(figsize=(12, 3.6 + 0.0 * len(traj)))
    ax.axis("off")
    n = len(traj)
    for i, t in enumerate(traj):
        m = t["metrics"]
        x = i / max(n, 1)
        ok = m["ncv"] == 0
        txt = (f"Step {t['step']}: {t['label'].split(' + ')[-1] if i else t['label']}\n"
               + ("\n".join(t["structure"])) + "\n\n"
               f"Gain {m['gain_dB']:.1f} dB, GBW {m['gbw_MHz']:.2f} MHz\nPM {m['pm_deg']:.1f}°, P {m['power_uW']:.1f} µW\n"
               f"FoM {m['fom']:.0f}  NCV {m['ncv']:.3f}\n" + ("meets specs" if ok else "violates specs")
               + ("" if t.get("accepted", True) else "\n→ backtracked"))
        ax.text(x + 0.005, 0.98, txt, va="top", ha="left", fontsize=8.5, family="monospace", color=INK if t.get("accepted", True) else INK2,
                bbox=dict(boxstyle="round,pad=0.5", fc="#ffffff", ec=BLUE if t.get("accepted", True) else "#b9b8b3", lw=1.5), transform=ax.transAxes)
        if i:
            ax.annotate("", xy=(x - 0.005, 0.5), xytext=(x - 0.03, 0.5), xycoords="axes fraction",
                        arrowprops=dict(arrowstyle="->", color=INK2, lw=1.5))
    ax.set_title(f"Design trajectory of the best run ({tag}, final FoM {float(best['fom']):.0f})", loc="left", fontsize=11, color=INK)
    fig.savefig(os.path.join(FIG, "trajectory_best_run.png"), dpi=180, bbox_inches="tight")
    fig.savefig(os.path.join(FIG, "trajectory_best_run.pdf"), bbox_inches="tight")
    return tag


if __name__ == "__main__":
    rows, g = load()
    md, agg = table(g)
    open(os.path.join(ROOT, "figures", "table_paper_vs_ours.md"), "w").write(md + "\n")
    with open(os.path.join(ROOT, "summary_table.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(agg[0])); w.writeheader(); [w.writerow(a) for a in agg]
    print(md)
    bar_figure(agg)
    print("trajectory:", trajectory_figure(rows))
