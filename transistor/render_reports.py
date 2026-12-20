#!/usr/bin/env python
"""Render the actual PVS DRC summary and LVS comparison report of a cell as PNG images (for slides)."""
import os, sys, re
from PIL import Image, ImageDraw, ImageFont
cell, pvdir, out = sys.argv[1], sys.argv[2], sys.argv[3]
f = ImageFont.truetype("DejaVuSansMono.ttf", 15)
def img(lines, title, path):
    W, H = 1400, 40 + 20 * (len(lines) + 2)
    im = Image.new("RGB", (W, H), (252, 252, 251)); d = ImageDraw.Draw(im)
    d.text((20, 10), title, fill=(11, 11, 11), font=ImageFont.truetype("DejaVuSans-Bold.ttf", 18))
    for i, l in enumerate(lines):
        col = (0, 120, 0) if ("Result      0" in l or "MATCH" in l and "MISMATCH" not in l or "CLEAN" in l.upper()) else (40, 40, 40)
        d.text((20, 45 + 20 * i), l.rstrip()[:150], fill=col, font=f)
    im.save(path)
drc = [l for l in open(os.path.join(pvdir, f"{cell}.drc.sum")) if l.startswith("RULECHECK")]
nz = [l for l in drc if "Result      0" not in l]
head = [f"PVS 23.10 DRC, deck gpdk180_drc.pvl (translated from the gpdk180 Diva deck), cell {cell}",
        f"{len(drc)} rule checks, {len(nz)} with violations  ->  {'DRC CLEAN' if not nz else 'VIOLATIONS'}", ""]
cols = [d.strip() for d in drc]
half = (len(cols) + 1) // 2
rows = [f"{cols[i]:<62} {cols[i + half] if i + half < len(cols) else ''}" for i in range(half)]
img(head + rows, f"{cell}: DRC summary ({os.path.basename(pvdir)}/{cell}.drc.sum)", os.path.join(out, f"{cell}_DRC_clean.png"))
rep = open(os.path.join(pvdir, f"{cell}.rep.cls")).read().splitlines()
keep = [l for l in rep[:60] if l.startswith("#####") and l.strip("# ") and "@" not in l][:22]
cs = [l for l in rep if l.startswith(cell + " ")][:1]
img(keep + ["", "CELL MATCH SUMMARY:  cell | initial pins lay:sch | compare pins lay:sch | status"] + cs,
    f"{cell}: LVS comparison report ({cell}.rep.cls)", os.path.join(out, f"{cell}_LVS_match.png"))
print("ok")
