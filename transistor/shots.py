#!/usr/bin/env python
"""Real Virtuoso screenshots from a separate GUI Virtuoso on DISPLAY :1 (independent of the user's CIW).
Usage: shots.py OUTDIR lib:cell:view[:name] ..."""
import os, subprocess, sys
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
items = [a.split(":") for a in sys.argv[2:]]
SCR = "/tmp/claude-1001/-home-arehman/cf990e73-aba1-436f-bb00-9bc675a92e49/scratchpad"
sk = ['errset(envSetVal("graphic" "stopLevel" \'int 32))']
for it in items:
    lib, cell, view = it[:3]; name = it[3] if len(it) > 3 else f"{cell}_{view}"
    sk.append(f'''let((w cv bb dx dy)
  w = geOpen(?lib "{lib}" ?cell "{cell}" ?view "{view}" ?mode "r")
  when(w
    w = hiGetCurrentWindow() hiResizeWindow(w list(0:0 1600:1200))
    cv = geGetWindowCellView(w) bb = cv~>bBox
    dx = 0.04*(xCoord(cadr(bb))-xCoord(car(bb))) dy = 0.04*(yCoord(cadr(bb))-yCoord(car(bb)))
    errset(hiZoomIn(w list(xCoord(car(bb))-dx:yCoord(car(bb))-dy xCoord(cadr(bb))+dx:yCoord(cadr(bb))+dy)))
    hiRedraw(w)
    hiExportImage(?fileName "{out}/{name}.png" ?window w ?width 1600 ?height 1200)
    printf("SHOT %s\\n" "{name}")
    hiCloseWindow(w)))''')
sk.append("exit()")
p = os.path.join(SCR, "shots.il"); open(p, "w").write("\n".join(sk) + "\n")
subprocess.run(["virtuoso", "-replay", p, "-log", p + ".log"], cwd="~/Cadence_Work",
               env=dict(os.environ, DISPLAY=":1"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
print([l.strip() for l in open(p + ".log", errors="ignore") if l.startswith("\\o SHOT") or "*Error*" in l])
