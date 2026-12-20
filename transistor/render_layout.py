#!/usr/bin/env python
"""Floorplan (unit grid, colour-coded groups) and GDS layout render for slides. Usage: render_layout.py CELL"""
import json, os, struct, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
GROUP = {"M1": ("input pair A (M1)", "#2a78d6"), "M2": ("input pair B (M2)", "#eb6834"),
         "M3": ("1st-stage load (M3/M4)", "#1baf7a"), "M4": ("1st-stage load (M3/M4)", "#1baf7a"),
         "M5": ("v1-gate group (M5, M10)", "#eda100"), "M10": ("v1-gate group (M5, M10)", "#eda100"),
         "MB0": ("ibias mirror (MB0, MB1, M8, M11)", "#e87ba4"), "MB1": ("ibias mirror (MB0, MB1, M8, M11)", "#e87ba4"),
         "M8": ("ibias mirror (MB0, MB1, M8, M11)", "#e87ba4"), "M11": ("ibias mirror (MB0, MB1, M8, M11)", "#e87ba4"),
         "M6": ("2nd-stage mirror (M6/M7)", "#6250d6"), "M7": ("2nd-stage mirror (M6/M7)", "#6250d6"),
         "M9": ("output PMOS (M9)", "#e34948"),
         "MB2": ("vbp mirror (MB2, M0, M12)", "#008300"), "M0": ("vbp mirror (MB2, M0, M12)", "#008300"), "M12": ("vbp mirror (MB2, M0, M12)", "#008300"),
         "DUM": ("dummy", "#c9c8c2")}


def main():
    cell = sys.argv[1]
    HERE = os.path.dirname(os.path.abspath(__file__))
    OUT = os.path.join(HERE, "final", cell)
    info = json.load(open(os.path.join(HERE, "runs", os.environ.get("RUNTAG", ""), f"layout_{cell}.json")))
    fig, ax = plt.subplots(figsize=(11, 12))
    seen = {}
    for u in info["units"]:
        dev = u["dev"]
        name, col = GROUP.get(dev, ("triode R (MR/MS)", "#52514e") if dev.startswith(("MR", "MS")) else ("?", "#000"))
        x0, w = u["x"] - 0.6, u["L"] + 1.2
        r = Rectangle((x0, u["y"]), w, u["W"], fc=col, ec="white", lw=0.6, alpha=0.95)
        ax.add_patch(r)
        if dev != "DUM":
            ax.text(x0 + w / 2, u["y"] + u["W"] / 2, dev, ha="center", va="center", fontsize=5.5, color="white", rotation=90 if w < 2 else 0)
        seen[name] = col
    for pn, (x0, y0, x1, y1) in info["rings"].items():
        ax.add_patch(Rectangle((x0 - 0.6, y0 - 0.6), x1 - x0 + 1.2, y1 - y0 + 1.2, fill=False, ec="#0b0b0b", lw=1.2))
        ring = "P+ ring (VSS)" if info["typ"][pn] == "n" else "N+ ring + Nwell (VDD)"
        ax.text(x0 - 0.6, y1 + 0.9, f"{pn}: {ring}", fontsize=8, color="#0b0b0b")
    for cname, side in info["capxy"]["caps"]:
        pass
    xc = info["capxy"]["x"]; y = 0.0
    for cname, side in info["capxy"]["caps"]:
        ax.add_patch(Rectangle((xc, y), side, side, fc="#f1f0ec", ec="#52514e", lw=1, hatch="//"))
        ax.text(xc + side / 2, y + side / 2, f"{cname}\nMIM {side:g}x{side:g} um", ha="center", va="center", fontsize=8)
        y += side + 3.0
    for n, xt in info["trunk"].items():
        ax.plot([xt, xt], [info["bbox"][1] + 3, info["bbox"][3] - 3], color="#9a9893", lw=0.6)
        ax.text(xt, info["bbox"][3] - 2.5, n, rotation=90, fontsize=6, ha="center", va="bottom", color="#52514e")
    ax.set_xlim(info["bbox"][0], info["bbox"][2]); ax.set_ylim(info["bbox"][1], info["bbox"][3] + 4)
    ax.set_aspect("equal"); ax.set_xlabel("x (um)"); ax.set_ylabel("y (um)")
    handles = [Rectangle((0, 0), 1, 1, fc=c) for c in seen.values()]
    ax.legend(handles, list(seen), loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)
    ax.set_title(f"{cell} floorplan: unit transistors by group, guard-ringed pools, M3 routing trunks, MIM caps", fontsize=10, loc="left")
    fig.savefig(os.path.join(OUT, f"{cell}_floorplan.png"), dpi=200, bbox_inches="tight")
    print("floorplan done")


    # ---- GDS render (flattened boundaries, SREF with translation only)
    def read_gds(path):
        d = open(path, "rb").read(); i = 0; cells = {}; cur = None; el = None
        while i < len(d):
            ln, rt = struct.unpack(">HH", d[i:i + 4]); body = d[i + 4:i + ln]
            if ln == 0: break
            if rt == 0x0606: cur = body.rstrip(b"\0").decode(); cells[cur] = []
            elif rt == 0x0800: el = dict(t="b")
            elif rt == 0x0A00: el = dict(t="s")
            elif rt == 0x0D02 and el is not None: el["layer"] = struct.unpack(">h", body[:2])[0]
            elif rt == 0x1206 and el is not None: el["sname"] = body.rstrip(b"\0").decode()
            elif rt == 0x1003 and el is not None:
                v = struct.unpack(">%di" % (len(body) // 4), body); el["xy"] = list(zip(v[0::2], v[1::2]))
            elif rt == 0x1100 and el is not None: cells[cur].append(el); el = None
            i += ln
        return cells
    cells = read_gds(os.path.join(OUT, "pv", f"{cell}.gds"))
    COL = {1: ("#9be29b", 0.5), 2: ("#e0e0a0", 0.25), 3: ("#ff4040", 0.6), 4: ("#80c0ff", 0.0), 5: ("#ffb080", 0.0), 6: ("#000000", 0.9),
           7: ("#3c6ee0", 0.45), 8: ("#202020", 0.9), 9: ("#d050d0", 0.40), 10: ("#202020", 0.9), 11: ("#20b0b0", 0.45), 14: ("#a07030", 0.35),
           30: ("#202020", 0.9), 31: ("#e0a020", 0.30)}
    fig, ax = plt.subplots(figsize=(11, 13))
    def draw(name, ox=0, oy=0, depth=0):
        for el in cells.get(name, []):
            if el["t"] == "s":
                (x, y), = el["xy"][:1]; draw(el["sname"], ox + x, oy + y, depth + 1)
            elif el.get("layer") in COL and COL[el["layer"]][1] > 0:
                xs = [p[0] for p in el["xy"]]; ys = [p[1] for p in el["xy"]]
                c, a = COL[el["layer"]]
                ax.add_patch(Rectangle(((min(xs) + ox) / 2000, (min(ys) + oy) / 2000), (max(xs) - min(xs)) / 2000, (max(ys) - min(ys)) / 2000,
                                       fc=c, ec=c, alpha=a, lw=0.1))
    draw(cell)
    ax.set_xlim(info["bbox"][0], info["bbox"][2]); ax.set_ylim(info["bbox"][1], info["bbox"][3] + 1); ax.set_aspect("equal")
    ax.set_facecolor("#101010"); ax.set_title(f"{cell} layout (gpdk180): oxide, poly, M1 (blue), M2 (magenta), M3 (cyan), M4 (amber), MIM", fontsize=10, loc="left")
    ax.set_xlabel("x (um)"); ax.set_ylabel("y (um)")
    fig.savefig(os.path.join(OUT, f"{cell}_layout.png"), dpi=220, bbox_inches="tight")
    print("layout done")


if __name__ == "__main__":
    main()
