#!/usr/bin/env python
"""NCDC-style presentation video (light background, blue text, NCDC logo) composed from real captures:
Virtuoso full-screen frames (make_video_full.py), ViVA plots of our own Spectre results, a terminal
screenshot of the agent log, and a console panel whose lines are taken from our logs/results.
Usage: compose_video.py OPAMP_S4"""
import os, sys, glob, math
import numpy as np
import imageio.v2 as iio
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SCR = "/tmp/claude-1001/-home-arehman/cf990e73-aba1-436f-bb00-9bc675a92e49/scratchpad"
ROOT = os.path.expanduser("~/atelier_repro")
cell = sys.argv[1] if len(sys.argv) > 1 else "OPAMP_S4"
FPS = 30
W, H = 1920, 1080

MONT = "/usr/share/fonts/julietaula-montserrat/Montserrat-%s.otf"
MONO = "/usr/share/fonts/dejavu/DejaVuSansMono%s.ttf"
_fc = {}


def F(style, size):
    k = (style, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(MONO % style if style in ("", "-Bold") else MONT % style, size)
    return _fc[k]


BG = (245, 248, 253); GRID = (228, 234, 244)
BLUE = (16, 76, 230); NAVY = (11, 31, 77); CYAN = (61, 214, 245); PINK = (240, 20, 90)
GREY = (120, 130, 150); CON_BG = (13, 22, 44); CON_TXT = (205, 214, 230)

# ----------------------------------------------------------------- static assets
LOGO = Image.open(os.path.join(ROOT, "ncdc_logo.png")).convert("RGBA")


def logo(h):
    return LOGO.resize((int(LOGO.width * h / LOGO.height), h), Image.LANCZOS)


def background():
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    for x in range(0, W, 48):
        d.line([(x, 0), (x, H)], fill=GRID)
    for y in range(0, H, 48):
        d.line([(0, y), (W, y)], fill=GRID)
    # soft blue glow top-left / cyan bottom-right
    g = Image.new("RGB", (W, H), BG); gd = ImageDraw.Draw(g)
    gd.ellipse([-500, -500, 700, 500], fill=(222, 232, 255)); gd.ellipse([1300, 650, 2400, 1500], fill=(222, 246, 252))
    g = g.filter(ImageFilter.GaussianBlur(160))
    return Image.blend(im, g, 0.45)


BGIMG = background()
STEPS = ["Agents", "Schematic", "Testbench", "Simulation", "Layout", "DRC · LVS", "Extraction", "Post-layout"]

# card geometry
CX, CY = 48, 146
VW, VH = 1354, 677           # Virtuoso / media panel (Virtuoso window aspect 2.0)
CW = 470                     # console width
CARD_W = VW + CW


def header(im, active):
    lg = logo(62); im.paste(lg, (48, 34), lg)
    d = ImageDraw.Draw(im)
    x = 1872
    for i in range(len(STEPS) - 1, -1, -1):
        s = STEPS[i]; f = F("SemiBold", 19); tw = d.textlength(s, font=f); bw = tw + 30
        x0 = x - bw
        if i == active:
            d.rounded_rectangle([x0, 44, x, 86], 21, fill=BLUE); d.text((x0 + 15, 54), s, font=f, fill="white")
        elif i < active:
            d.rounded_rectangle([x0, 44, x, 86], 21, fill=(223, 232, 253)); d.text((x0 + 15, 54), s, font=f, fill=BLUE)
        else:
            d.rounded_rectangle([x0, 44, x, 86], 21, outline=(200, 208, 222), width=2); d.text((x0 + 15, 54), s, font=f, fill=GREY)
        x = x0 - 10


def rich(d, xy, text, font, base=NAVY, hi=BLUE, center=False):
    """text with *highlighted* parts"""
    parts = text.split("*"); tw = sum(d.textlength(p, font=font) for p in parts)
    x, y = xy
    if center:
        x = (W - tw) / 2
    for i, p in enumerate(parts):
        d.text((x, y), p, font=font, fill=hi if i % 2 else base); x += d.textlength(p, font=font)


def footer(im):
    d = ImageDraw.Draw(im)
    s = "NUST Chip Design Centre  ·  LLM agents (Claude) driving Cadence Virtuoso IC23.1 + Spectre  ·  gpdk180, 1.8 V"
    d.text(((W - d.textlength(s, font=F("Medium", 18))) / 2, 1034), s, font=F("Medium", 18), fill=GREY)


def console(lines, nshow, step_no, title):
    im = Image.new("RGB", (CW, VH), CON_BG); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, CW, 40], fill=(20, 33, 64))
    for k, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([14 + k * 20, 14, 26 + k * 20, 26], fill=c)
    d.text((84, 11), "claude  ›  design console", font=F("", 16), fill=(150, 165, 200))
    f = F("", 16); lh = 23; top = 54; maxl = (VH - 40 - 12 - 86) // lh
    vis = lines[:nshow][-maxl:]
    for j, s in enumerate(vis):
        col = CON_TXT
        if s.startswith("["):
            col = (255, 214, 102)
        elif s.startswith("✓"):
            col = (88, 222, 140)
        elif s.startswith("$"):
            col = CYAN
        elif s.startswith("✗") or s.startswith("!"):
            col = (255, 120, 120)
        d.text((16, top + j * lh), s, font=f, fill=col)
    if nshow < len(lines) and (nshow % 2 == 0):
        d.rectangle([16, top + len(vis) * lh + 3, 26, top + len(vis) * lh + 19], fill=CON_TXT)
    # step label strip
    d.rectangle([0, VH - 86, CW, VH], fill=(23, 40, 82))
    d.text((22, VH - 66), f"{step_no} / 8", font=F("Bold", 30), fill=CYAN)
    d.text((22 + d.textlength(f'{step_no} / 8', font=F('Bold', 30)) + 18, VH - 64), title, font=F("SemiBold", 28), fill="white")
    return im


def panel_fit(img, bg=(16, 20, 28)):
    p = Image.new("RGB", (VW, VH), bg)
    s = min(VW / img.width, VH / img.height)
    r = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)
    p.paste(r, ((VW - r.width) // 2, (VH - r.height) // 2)); return p


SHADOW = None


def frame(panel, con_lines, nshow, active, caption, badge=None):
    global SHADOW
    im = BGIMG.copy()
    header(im, active)
    card = Image.new("RGB", (CARD_W, VH)); card.paste(panel, (0, 0))
    card.paste(console(con_lines, nshow, active + 1, STEPS[active]), (VW, 0))
    mask = Image.new("L", (CARD_W, VH), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, CARD_W - 1, VH - 1], 18, fill=255)
    if SHADOW is None:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle([CX + 6, CY + 14, CX + CARD_W + 6, CY + VH + 14], 22, fill=(20, 40, 90, 70))
        SHADOW = sh.filter(ImageFilter.GaussianBlur(16))
    im = Image.alpha_composite(im.convert("RGBA"), SHADOW).convert("RGB")
    im.paste(card, (CX, CY), mask)
    d = ImageDraw.Draw(im)
    if badge:
        f = F("Bold", 20); tw = d.textlength(badge, font=f)
        d.rounded_rectangle([CX + 18, CY + VH - 52, CX + 18 + tw + 28, CY + VH - 16], 18, fill=(255, 196, 64))
        d.text((CX + 32, CY + VH - 46), badge, font=f, fill=NAVY)
    rich(d, (0, CY + VH + 36), caption, F("SemiBold", 38), center=True)
    footer(im)
    return np.array(im)


# ----------------------------------------------------------------- sources
FR = os.path.join(SCR, f"frames_full_{cell}")


def vframes(key):
    return sorted(glob.glob(f"{FR}/{key}_*.png"))


def vimg(path, mask_pe=True):
    im = Image.open(path).convert("RGB")
    if mask_pe:     # blank the Property Editor "Library" value (library name not shown in the video)
        d = ImageDraw.Draw(im); px = im.getpixel((100, 689)); d.rectangle([104, 680, 178, 698], fill=px)
    return im.crop((0, 62, 1718, 920))      # whole Virtuoso window below its title bar


def viva(name):
    return Image.open(f"{SCR}/viva_{name}.png").convert("RGB").crop((200, 83, 1200, 882))


LOGSHOT = Image.open(f"{SCR}/log2_full.png").convert("RGB").crop((0, 27, 1171, 515))
TRAJ = Image.open(os.path.join(ROOT, "figures", "trajectory_best_run.png")).convert("RGB")
TRAJ = TRAJ.crop((0, 0, TRAJ.width, 370))
_l = Image.open(os.path.join(ROOT, "layout", f"{cell}_LVS_match.png")).convert("RGB").crop((0, 0, 1400, 246))  # stop above file paths
_d = Image.open(os.path.join(ROOT, "layout", f"{cell}_DRC_clean.png")).convert("RGB").crop((0, 0, 1400, 300))
LVSIMG = Image.new("RGB", (1400, 300 + 30 + 246), (250, 250, 248)); LVSIMG.paste(_d, (0, 0)); LVSIMG.paste(_l, (0, 330))

# ----------------------------------------------------------------- content (all from our logs/results)
CON = {
 0: ["[1/8] LLM agents · spec S-4",
     "gain>85 dB GBW>0.7 MHz PM>55° P<50 µW",
     "NMCF → +RC(v1,vout) → +RC(v2,vout)",
     "✓ best design kept (backtracking)"],
 1: ["[2/8] Transistors + schematic",
     "gm/Id lookup → W/L (unit W 1 µm)",
     "refine: 100 sims, 5 corners,",
     "        layout parasitics included",
     "M1,M2  pmos L=0.99u m=2  input pair",
     "M3,M4  nmos L=1.37u      mirror",
     "M0     pmos L=1u         tail",
     "M5,M6,M7  feed-forward path",
     "M9  pmos L=0.35u  output (PMOS)",
     "M10 nmos L=1.37u m=3  output",
     "M12 pmos L=1u m=3  output bias",
     "MR0    triode R  L=2.45u",
     "MS0-2  triode R  3 × 8.63u",
     "C1 MIM 29.6 × 29.6 µm",
     "C2 MIM 44.7 × 44.7 µm",
     "$ schCheck",
     "✓ 0 errors, 0 warnings · saved",
     "✓ symbol: vinp vinn → vout"],
 2: ["[3/8] Testbench",
     "XDUT  OPAMP_S4 symbol",
     "VDD   1.8 V",
     "Ibias 0.444 µA",
     "vinp  0.9 V + AC 1 V",
     "RF 1 GΩ / CF 1 F  (DC feedback)",
     "CL 10 pF  ‖  RL 1 MΩ",
     "$ schCheck",
     "✓ 0 errors, 0 warnings · saved"],
 3: ["[4/8] Spectre · schematic",
     "gain 94.6 dB   GBW 0.81 MHz",
     "PM 87.2°       P 8.46 µW",
     "✓ all 5 corners meet S-4",
     "✓ FoM 960 MHz·pF/mW"],
 4: ["[5/8] Layout · gpdk180",
     "unit transistors W 1 µm × m",
     "pools: input pair | NMOS | PMOS",
     "       | long-L resistors",
     "common centroid: pair, mirrors",
     "dummies at every row end",
     "P+ ring → VSS, N+ ring → VDD",
     "MIM C1, C2 beside the core",
     "VDD/VSS rings, M2 tracks,",
     "M3 trunks",
     "vinp = vinn = 25.63 µm M2,",
     "        0.60 µm M3, 2 via1",
     "✓ differential pair balanced"],
 5: ["[6/8] PVS DRC + LVS",
     "$ strmout → OPAMP_S4.gds",
     "$ pvs -drc  (gpdk180 rules)",
     "102 rule checks",
     "✓ 0 violations · DRC clean",
     "$ pvs -lvs  layout vs schematic",
     "pins 6 : 6",
     "✓ LVS MATCH",
     "deck: translated from the",
     "      gpdk180 Diva rules"],
 6: ["[7/8] Quantus RC extraction",
     "$ qrc -cmd qrc.ccl",
     "✓ 1,456 resistors",
     "✓ 4,864 capacitors",
     "→ Spectre netlist (pex2scs)",
     "same testbench, 5 corners"],
 7: ["[8/8] Post-layout (RC extracted)",
     "PM 87.2° → 85.7°",
     "FoM 960 → 959 MHz·pF/mW",
     "✓ all 5 corners still pass"],
}

# scenes: (active step, [(panel source, seconds)], caption, badge)
def seq(key, secs):
    return [("v", f, secs / max(1, len(vframes(key)))) for f in vframes(key)]


def seqp(key, split, secs_a, secs_b, hold=0.0):
    """frames before `split` share secs_a, the rest share secs_b; optional hold on the last frame"""
    fs = vframes(key)
    out = [("v", f, secs_a / split) for f in fs[:split]] + [("v", f, secs_b / (len(fs) - split)) for f in fs[split:]]
    if hold:
        out.append(("v", fs[-1], hold))
    return out


SCENES = [
    (0, [("img_w", TRAJ, 3.0)],
     "Claude agents pick the topology: *nested Miller + two RC branches*", None),
    (1, seqp("a_sch", 168, 5.5, 12.8, hold=0.0) + [("vs", vframes("b_sym")[0], 2.0)],
     "Sizes mapped to gpdk180 transistors, *schematic drawn in Virtuoso*", "replay of Claude's generator script"),
    (2, seq("c_tb", 7.0), "Testbench: *10 pF and 1 MΩ load*, DC feedback, bias current", "replay of Claude's generator script"),
    (3, [("viva", "ac_sch", 4.0)],
     "Spectre: *94.6 dB, 0.81 MHz, 87° PM at 8.5 µW*, all corners pass", None),
    (4, seqp("d_lay", 271, 15.0, 5.0, hold=1.5), "Analog layout: *unit transistors, common centroid, guard rings, dummies*", "replay of Claude's generator script"),
    (5, [("img_w", LVSIMG, 4.0)], "*DRC clean, LVS match* with Cadence PVS", None),
    (6, [("v", vframes("d_lay")[-1], 3.0)], "Quantus extracts *1,456 resistors and 4,864 capacitors*", None),
    (7, [("viva", "ac_both", 4.0)],
     "Post-layout: *PM 85.7°, FoM 959 MHz·pF/mW*, all corners pass", None),
]


def panel_of(kind, src):
    if kind == "v":
        return panel_fit(vimg(src, mask_pe="d_lay" not in src))
    if kind == "vs":
        return panel_fit(vimg(src, True))
    if kind == "viva":
        return panel_fit(viva(src))
    if kind == "img":
        return panel_fit(src, bg=(255, 255, 255))
    if kind == "img_w":
        return panel_fit(src, bg=(255, 255, 255))


def intro(t, T):
    im = BGIMG.copy(); d = ImageDraw.Draw(im)
    a = min(1, t / 0.6)
    lg = logo(150); im.paste(lg, (130, 150), lg)
    d.text((130, 360), "AI agents", font=F("Bold", 96), fill=BLUE)
    d.text((130 + d.textlength("AI agents ", font=F("Bold", 96)), 360), "×", font=F("Bold", 96), fill=NAVY)
    d.text((130, 470), "Cadence Virtuoso", font=F("Bold", 96), fill=(23, 110, 235))
    d.text((134, 610), "Two-stage opamp, from specification to post-layout", font=F("SemiBold", 40), fill=NAVY)
    d.text((134, 668), "Topology, sizing, schematic, testbench, layout, DRC/LVS and extraction by Claude", font=F("Medium", 30), fill=GREY)
    d.rounded_rectangle([130, 750, 1430, 900], 18, fill=(230, 238, 255))
    d.text((158, 770), "Time Claude took for this opamp", font=F("SemiBold", 28), fill=BLUE)
    d.text((158, 812), "≈ 1 h of active work, 25 Nov 2026 00:26 → 09:40 (with usage-limit pauses;", font=F("Medium", 25), fill=NAVY)
    d.text((158, 846), "sizing simulations kept running). Replaying the finished generators takes ≈ 25 s.", font=F("Medium", 25), fill=NAVY)
    footer(im)
    arr = np.array(im)
    return (arr * a + np.array(BGIMG) * (1 - a)).astype(np.uint8) if a < 1 else arr


def outro():
    im = BGIMG.copy(); d = ImageDraw.Draw(im)
    lg = logo(90); im.paste(lg, (130, 90), lg)
    d.text((130, 230), "Result: OPAMP_S4 after layout", font=F("Bold", 64), fill=BLUE)
    vals = [("94.6 dB", "gain"), ("0.81 MHz", "GBW"), ("85.7°", "phase margin"), ("8.46 µW", "power"), ("959", "FoM, MHz·pF/mW")]
    x = 130
    for v, k in vals:
        d.rounded_rectangle([x, 340, x + 310, 510], 20, fill="white", outline=(205, 216, 240), width=2)
        d.text((x + 24, 368), v, font=F("Bold", 50), fill=NAVY); d.text((x + 26, 444), k, font=F("Medium", 26), fill=GREY)
        x += 334
    ok = ["DRC clean", "LVS match", "5 / 5 process corners pass", "spec S-4 met before and after layout"]
    x = 130
    for s in ok:
        f = F("SemiBold", 28); ck = ImageFont.truetype("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", 28)
        tw = d.textlength(s, font=f) + 36
        d.rounded_rectangle([x, 560, x + tw + 40, 616], 28, fill=(223, 232, 253))
        d.text((x + 20, 570), "✓", font=ck, fill=BLUE); d.text((x + 56, 570), s, font=f, fill=BLUE); x += tw + 60
    d.text((130, 680), "Time Claude took: ≈ 1 h of active work for this opamp", font=F("SemiBold", 36), fill=NAVY)
    d.text((130, 732), "(25 Nov 2026, 00:26 → 09:40 including usage-limit pauses)", font=F("Medium", 28), fill=GREY)
    d.text((130, 800), "Every number in this video comes from our own Spectre / PVS / Quantus runs.", font=F("Medium", 28), fill=GREY)
    footer(im)
    return np.array(im)


out = os.path.join(ROOT, "layout", f"{cell}_NCDC_video.mp4")
wr = iio.get_writer(out, fps=FPS, codec="libx264", quality=8, macro_block_size=8)
total = 0
T_INTRO = 4.0
for i in range(int(T_INTRO * FPS)):
    wr.append_data(intro(i / FPS, T_INTRO)); total += 1
for active, items, cap, badge in SCENES:
    lines = CON[active]
    dur = sum(s for _, _, s in items); nfr = int(round(dur * FPS))
    # console reveal over the first 80 % of the scene
    acc = 0.0; fidx = 0; cache = {}
    sched = []
    for kind, src, s in items:
        acc += s * FPS
        while fidx < round(acc):
            sched.append((kind, src)); fidx += 1
    for j, (kind, src) in enumerate(sched):
        key = (kind, id(src) if not isinstance(src, str) else src)
        if key not in cache:
            cache.clear(); cache[key] = panel_of(kind, src)
        nshow = min(len(lines), 1 + int(len(lines) * j / max(1, 0.8 * len(sched))))
        wr.append_data(frame(cache[key], lines, nshow, active, cap, badge)); total += 1
    print("scene", active, STEPS[active], round(len(sched) / FPS, 1), "s", flush=True)
o = outro()
for i in range(int(6.0 * FPS)):
    wr.append_data(o); total += 1
wr.close()
print(out, round(total / FPS, 1), "s")
