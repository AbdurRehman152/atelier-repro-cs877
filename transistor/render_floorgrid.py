#!/usr/bin/env python
"""Grid floorplan (not to scale): one box per unit transistor, rows/pools as placed, colour = matching group."""
import json, os, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_layout import GROUP  # noqa  (re-uses colours; render_layout guards its main code by env)

cell = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
info = json.load(open(os.environ.get("LAYJSON") or os.path.join(HERE, "runs", os.environ.get("RUNTAG", ""), f"layout_{cell}.json")))
rj = os.path.join(HERE, "final", cell, "results.json")
if os.path.exists(rj) and "roles" in json.load(open(rj)):
    roles = json.load(open(rj))["roles"]
    COLS = {"in_inp": ("input pair (inp side)", "#2a78d6"), "in_inn": ("input pair (inn side)", "#eb6834"),
            "nl_outn": ("NMOS latch pair", "#1baf7a"), "nl_outp": ("NMOS latch pair", "#1baf7a"),
            "pl_outn": ("PMOS latch pair", "#6250d6"), "pl_outp": ("PMOS latch pair", "#6250d6"),
            "rs_outn": ("output reset switches", "#eda100"), "rs_outp": ("output reset switches", "#eda100"),
            "rs_xp": ("internal-node reset switches", "#e87ba4"), "rs_xn": ("internal-node reset switches", "#e87ba4"),
            "tail": ("clocked tail", "#e34948")}
    GROUP = {name: COLS[r] for r, name in roles.items() if r in COLS and isinstance(name, str)}
    GROUP["DUM"] = ("dummy", "#c9c8c2")
pools = []
for u in info["units"]:
    if u["pool"] not in pools:
        pools.append(u["pool"])
pools = list(reversed(pools))                      # top of the layout first
fig, axes = plt.subplots(len(pools), 1, figsize=(9, 2.3 * len(pools) + 1), constrained_layout=True)
legend = {}
for ax, pn in zip(axes, pools):
    us = [u for u in info["units"] if u["pool"] == pn]
    rows = sorted({u["y"] for u in us}, reverse=True)
    ncol = max(sum(1 for u in us if u["y"] == y) for y in rows)
    for ri, y in enumerate(rows):
        ru = sorted([u for u in us if u["y"] == y], key=lambda u: u["x"])
        off = (ncol - len(ru)) / 2
        for ci, u in enumerate(ru):
            dev = u["dev"]
            name, col = GROUP.get(dev, ("triode R (MR/MS)", "#52514e") if dev.startswith(("MR", "MS")) else ("?", "#000"))
            legend[name] = col
            ax.add_patch(Rectangle((off + ci + 0.05, -ri + 0.05), 0.9, 0.9, fc=col, ec="white"))
            lab = "D" if dev == "DUM" else dev
            ax.text(off + ci + 0.5, -ri + 0.55, lab, ha="center", va="center", fontsize=8, color="#0b0b0b" if dev == "DUM" else "white", weight="bold")
            if dev != "DUM":
                ax.text(off + ci + 0.5, -ri + 0.22, f"{u['W']:g}/{u['L']:g}", ha="center", va="center", fontsize=5.5, color="white")
    ring = "P+ guard ring to VSS" if info["typ"][pn] == "n" else "N+ guard ring + Nwell to VDD"
    ax.add_patch(Rectangle((-0.25, -len(rows) + 0.8), ncol + 0.5, len(rows) + 0.4, fill=False, ec="#0b0b0b", lw=2.5))
    ax.set_title(f"{pn}  ({ring}; tap strips between rows; dummies on the whole perimeter)", fontsize=9, loc="left")
    ax.set_xlim(-0.5, ncol + 0.5); ax.set_ylim(-len(rows) + 0.6, 1.4); ax.set_aspect("equal"); ax.axis("off")
handles = [Rectangle((0, 0), 1, 1, fc=c) for c in legend.values()]
fig.legend(handles, list(legend), loc="lower center", ncol=3, fontsize=8, frameon=False, bbox_to_anchor=(0.5, -0.06))
fig.suptitle(f"{cell} floorplan grid (unit W/L in um, not to scale): common-centroid groups, top = top of layout", fontsize=10)
out = os.path.join(HERE, "final", cell, f"{cell}_floorplan_grid.png")
fig.savefig(out, dpi=200, bbox_inches="tight"); print(out)
