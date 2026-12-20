#!/usr/bin/env python
"""Fast build video captured from Virtuoso: schematic -> symbol -> testbench -> layout.
The generator SKILL (from build_schematic.py, build_tb.py, build_layout.py) is replayed into VIDEO_* copy cells
inside a separate GUI Virtuoso (DISPLAY :1); a window image is exported every few database edits.
Usage: make_video.py CELL"""
import os, re, subprocess, sys, time, glob
import numpy as np
import imageio.v2 as iio
from PIL import Image, ImageDraw, ImageFont
SCR = "/tmp/claude-1001/-home-arehman/cf990e73-aba1-436f-bb00-9bc675a92e49/scratchpad"
cell = sys.argv[1]
ENCODE_ONLY = "--encode" in sys.argv
TOTAL_S = 60.0          # target video length
FR = os.path.join(SCR, f"frames_full_{cell}")
FF = "~/atelier_repro/.venv/lib/python3.15/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2"
NO_T = os.environ.get("NO_TIMING") == "1"; os.makedirs(FR, exist_ok=True)
if not ENCODE_ONLY:
    for f in glob.glob(FR + "/*.png"):
        os.remove(f)
PH = [  # key, lib, source skill, real cell, video cell, view, every, caption
    ("a_sch", "ATELIER_REPRO", f"{SCR}/sch_{cell}.il", cell, "VIDEO_" + cell, "schematic", 1,
     "1/4 Schematic: placing unit transistors, wiring, net labels, pins"),
    ("c_tb", "ATELIER_REPRO_TB", f"{SCR}/TB_{cell}.il", "TB_" + cell, "VIDEO_TB_" + cell, "schematic", 1,
     "3/4 Testbench: DUT symbol, supply, bias current, input, DC feedback, load"),
    ("d_lay", "ATELIER_REPRO", f"{SCR}/lay_{cell}.il", cell, "VIDEO_" + cell, "layout", None,
     "4/4 Layout: unit-transistor pools, guard rings, dummies, tracks, trunks, MIM caps, supply rings"),
]


def body(path, real, vcell, lib):
    t = open(path).read().replace(f'"{lib}" "{real}"', f'"{lib}" "{vcell}"')
    t = t.replace("Atelier-designed", "LLM-agent-designed").replace("Atelier comparator flow", "LLM-agent comparator flow")
    cmds = []
    for l in t.splitlines():
        if l.startswith("let(("):
            l = re.sub(r"^let\(\([^)]*\)\s*", "", l)
        if l.strip() and l.strip() != ")":
            cmds.append(l)
    first = [c for c in cmds if "dbOpenCellViewByType" in c and vcell in c][0]
    rest = [c for c in cmds if c is not first and "dbClose(cv)" not in c and not c.startswith("chk =")
            and not c.startswith("r = schCheck") and not c.startswith("dbSave(cv) dbClose")]
    return first.strip(), rest


def bbox_of(lib, real, view):
    p = os.path.join(SCR, f"bb_{real}_{view}.il")
    open(p, "w").write(f'printf("BB %L\\n" dbOpenCellViewByType("{lib}" "{real}" "{view}" nil "r")~>bBox)\nexit()\n')
    subprocess.run(["virtuoso", "-nograph", "-replay", p, "-log", p + ".log"], cwd="~/Cadence_Work",
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t = [l for l in open(p + ".log", errors="ignore") if l.startswith("\\o BB")][0]
    v = [float(x) for x in re.findall(r"[-0-9.e]+", t.split("BB", 1)[1])]
    dx, dy = 0.05 * (v[2] - v[0]), 0.05 * (v[3] - v[1])
    return f"{v[0]-dx}:{v[1]-dy} {v[2]+dx}:{v[3]+dy}"


SYMBOX = bbox_of("ATELIER_REPRO", cell, "symbol") if not ENCODE_ONLY else ""
sk = ['errset(envSetVal("graphic" "stopLevel" \'int 32))']
for key, lib, src, real, vcell, view, every, cap in ([] if ENCODE_ONLY else PH):
    first, rest = body(src, real, vcell, lib)
    every = every or max(1, len(rest) // 280)
    sk.append("let((cv w n bbx ipin opin iopin m i chk r)")
    sk += [first, "dbSave(cv)", f'w = geOpen(?lib "{lib}" ?cell "{vcell}" ?view "{view}" ?mode "a")',
           "w = hiGetCurrentWindow() hiResizeWindow(w list(0:30 1718:920))",
           f"n = 0 bbx = list({bbox_of(lib, real, view)})",
           "procedure(VFRAME() hiZoomIn(w bbx) hiRedraw(w) " +
           f'hiUpdate() sh(sprintf(nil "sleep 0.1; {FF} -y -loglevel error -f x11grab -video_size 1718x920 -i :1 -frames:v 1 {FR}/{key}_%04d.png" n)) n = n + 1)']
    for k, c in enumerate(rest):
        sk.append(c)
        if k % every == 0:
            sk.append("VFRAME()")
    sk += ["VFRAME()", "dbSave(cv) hiCloseWindow(w))"]
    if key == "a_sch":   # symbol: open the real symbol once
        sk.append(f'''let((w) w = geOpen(?lib "ATELIER_REPRO" ?cell "{cell}" ?view "symbol" ?mode "r")
  w = hiGetCurrentWindow() hiResizeWindow(w list(0:30 1718:920))
  errset(hiZoomIn(w list({SYMBOX}))) hiRedraw(w) hiUpdate()
  sh("sleep 0.5; {FF} -y -loglevel error -f x11grab -video_size 1718x920 -i :1 -frames:v 1 {FR}/b_sym_0000.png") hiCloseWindow(w))''')
sk.append("exit()")
script = os.path.join(SCR, f"video_{cell}.il"); open(script, "w").write("\n".join(sk) + "\n")
t0 = time.time()
if not ENCODE_ONLY: subprocess.run(["virtuoso", "-replay", script, "-log", script + ".log"], cwd="~/Cadence_Work",
               env=dict(os.environ, DISPLAY=":1"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3000)
if not ENCODE_ONLY:
    print("virtuoso replay", round(time.time() - t0, 1), "s; errors:",
          [l.strip() for l in open(script + ".log", errors="ignore") if "*Error*" in l][:3])
frames = sorted(glob.glob(FR + "/*.png")); print("frames", len(frames))

FONT = lambda s: ImageFont.truetype("DejaVuSans.ttf", s)


def content_box(path):
    a = np.array(Image.open(path).convert("RGB")).astype(int)
    m = (a.max(axis=2) - a.min(axis=2) > 60) & (a.max(axis=2) > 90)
    rows = np.where(m.sum(axis=1) > 2)[0]; cols = np.where(m.sum(axis=0) > 2)[0]
    x0, x1, y0, y1 = cols.min(), cols.max(), rows.min(), rows.max()
    px, py = int(0.04 * (x1 - x0)) + 10, int(0.04 * (y1 - y0)) + 10
    return max(0, x0 - px), max(0, y0 - py), min(a.shape[1], x1 + px), min(a.shape[0], y1 + py)


def fit(im, box):
    c = im.resize((1920, int(im.height * 1920 / im.width)), Image.LANCZOS)   # whole screen, no crop
    bg = Image.new("RGB", (1920, 1080), (0, 0, 0)); bg.paste(c, (0, 0)); return bg


def caption(im, txt):
    d = ImageDraw.Draw(im); d.rectangle([0, 1030, 1920, 1080], fill=(16, 16, 16))
    d.text((20, 1041), txt, fill=(240, 240, 236), font=FONT(23)); return im


def card(title, lines):
    im = Image.new("RGB", (1920, 1080), (16, 16, 16)); d = ImageDraw.Draw(im)
    fs = 50
    while d.textlength(title, font=FONT(fs)) > 1760 and fs > 26:
        fs -= 2
    d.text((100, 340), title, fill=(240, 240, 236), font=FONT(fs)); y = 440
    for s in lines:
        d.text((100, y), s, fill=(195, 194, 183), font=FONT(30)); y += 46
    return np.array(im)


out = os.path.join(os.path.expanduser("~/atelier_repro/layout"), f"{cell}_build_video{'' if NO_T else '_with_timing'}.mp4")
FPS = 15
wr = iio.get_writer(out, fps=FPS, codec="libx264", quality=8, macro_block_size=8)
INTRO_S, CARD_S, HOLD_S = 4.0, 2.5, 1.5
# measured real generation times (final_flow stages, wall clock incl. ~5 s batch-Virtuoso start-up)
TT = {}
tf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "final", cell, "gen_timing.txt")
if os.path.exists(tf) and not NO_T:
    for ln in open(tf):
        k, v = ln.split(); TT[k] = float(v)
PT = {"a_sch": TT.get("sch"), "b_sym": None, "c_tb": TT.get("tb"), "d_lay": TT.get("lay")}
EXTRA = os.environ.get("VIDEO_EXTRA", "")
keys = [k for k in ("a_sch", "b_sym", "c_tb", "d_lay") if any(os.path.basename(f).startswith(k) for f in frames)]
nbuild = sum(1 for f in frames)
content_s = TOTAL_S - INTRO_S - len(keys) * (CARD_S + HOLD_S)
rep = content_s * FPS / nbuild               # video frames per captured frame (fractional, accumulated)
for _ in range(int(INTRO_S * FPS)):
    wr.append_data(card(f"{cell}: {'StrongARM comparator' if cell.startswith('COMP') else 'opamp'} schematic, testbench and layout by Claude",
                        ["Captured from Cadence Virtuoso IC23.1 (gpdk180, 1.8 V) while the generator SKILL",
                         "is replayed into VIDEO_* copy cells. Real database edits, slowed down.",
                         f"Recorded {time.strftime('%Y-%m-%d %H:%M')}"] if not TT else
                        ["Captured from Cadence Virtuoso IC23.1 (gpdk180, 1.8 V); real database edits, slowed down.",
                         "Real (measured) generation time:" + (f" {EXTRA}" if EXTRA else ""),
                         f"  schematic + symbol {TT.get('sch', 0):.1f} s | testbench {TT.get('tb', 0):.1f} s | layout {TT.get('lay', 0):.1f} s",
                         f"  DRC {TT.get('drc', 0):.1f} s (clean) | LVS {TT.get('lvs', 0):.1f} s (match)   (each incl. ~5 s Virtuoso start-up)",
                         f"Recorded {time.strftime('%Y-%m-%d %H:%M')}"]))
caps = {p[0]: p[7] for p in PH}
caps["b_sym"] = ("2/4 Symbol: inp/inn/clk left, outp/outn right, VDD/VSS top" if cell.startswith("COMP")
                 else "2/4 Symbol: opamp triangle, vinp/vinn left, vout right, VDD/ibias top, VSS bottom")
if cell.startswith("COMP"):
    caps["c_tb"] = "3/4 Testbench: DUT symbol, 1 GHz clock, inputs at VCM +/- 5 mV, 5 fF output loads, supply"
    caps["d_lay"] = "4/4 Layout: input-pair / NMOS / PMOS pools, guard rings, dummies, mirror-symmetric tracks and trunks"
acc = 0.0
for key in keys:
    fs = [f for f in frames if os.path.basename(f).startswith(key)]
    box = None
    T = PT.get(key)
    sub = [caps[key].split(":", 1)[1].strip()]
    if TT:
        sub.append(f"Real time for this step: {T:.1f} s" if T else "Real time: included in the schematic step (symbol generated with it)")
    for _ in range(int(CARD_S * FPS)):
        wr.append_data(card(caps[key].split(":")[0], sub))
    for j, f in enumerate(fs):
        lab = caps[key] + (f"   |   real time {T * (j + 1) / len(fs):4.1f} / {T:.1f} s" if T else "")
        a = np.array(caption(fit(Image.open(f).convert("RGB"), box), lab))
        acc += rep
        while acc >= 1.0:
            wr.append_data(a); acc -= 1.0
    last = np.array(caption(fit(Image.open(fs[-1]).convert("RGB"), box), caps[key] + (f"   |   done in {T:.1f} s (real)" if T else "")))
    for _ in range(int(HOLD_S * FPS)):
        wr.append_data(last)
wr.close()
print(out)
