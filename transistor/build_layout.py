#!/usr/bin/env python
"""Generate the opamp layout in ATELIER_REPRO (gpdk180) from refined.json, drawing raw shapes.

Structure
- Unit transistors (unit W x multiplier), one diffusion per unit, pitch L+1.6 um.
- Row: gate poly contacted ABOVE the diffusion -> M1 stub -> Via1 -> one horizontal M2 track per gate net;
       S/D M1 strips go BELOW -> Via1 -> one horizontal M2 track per S/D net.
- Pools (own guard ring + dummy perimeter): PMOS sea, input pair, NMOS sea (load pair on top), triode-R pool.
  P+ ring (VSS) around NMOS pools, N+ ring in Nwell (VDD) around PMOS pools. Dummy rows top/bottom,
  dummy units at both row ends; dummies tied to the supply.
- Common centroid inside each same-gate group (low multiplicity in the middle, the rest mirrored).
- Global routing: M2 tracks extend to vertical M3 trunks in a left or a right channel (differential nets
  use mirror-symmetric channels); MIM caps on the right, connected with M4; M4 VDD/VSS rings around the block.
Usage: build_layout.py refined.json CELL
"""
import json, math, os, subprocess, sys
LIB = "ATELIER_REPRO"
BR = os.path.expanduser("~/virtuoso-bridge-lite/.venv/bin/virtuoso-bridge")
R5 = lambda v: round(v * 200) / 200.0          # 0.005 um grid
TRK = 0.7                                       # M2 track pitch (0.4 wide + 0.3 space)


class LY:
    def __init__(s):
        s.sk = []; s.rects = []

    def rect(s, lay, x0, y0, x1, y1, purp="drawing"):
        x0, x1 = sorted((R5(x0), R5(x1))); y0, y1 = sorted((R5(y0), R5(y1)))
        if x1 - x0 < 1e-6 or y1 - y0 < 1e-6:
            return
        s.sk.append(f'dbCreateRect(cv list("{lay}" "{purp}") list({x0}:{y0} {x1}:{y1}))')
        s.rects.append((lay, x0, y0, x1, y1))

    def cut(s, lay, cx, cy):
        cx, cy = R5(cx), R5(cy)                 # snap the centre first so the cut stays exactly 0.2 x 0.2
        s.rect(lay, cx - 0.1, cy - 0.1, cx + 0.1, cy + 0.1)

    def label(s, lay, x, y, txt, h=0.4):
        s.sk.append(f'dbCreateLabel(cv list("{lay}" "pin") {R5(x)}:{R5(y)} "{txt}" "centerCenter" "R0" "roman" {h})')

    def inst(s, lib, cell, name, x, y, params):
        ps = " ".join(f'list("{k}" "float" {v})' for k, v in params.items())
        s.sk.append(f'dbCreateParamInstByMasterName(cv "{lib}" "{cell}" "layout" "{name}" {R5(x)}:{R5(y)} "R0" 1 list({ps}))')


# ------------------------------------------------------------------ row
class Row:
    """units: list of dict(dev, g, s, d, L, W). Placed centred at x=0 relative, y0 = diffusion bottom."""

    def __init__(s, units, typ, W, name):
        s.units, s.typ, s.W, s.name = units, typ, W, name
        x = 0.0
        for u in units:
            u["x"] = x
            x += u["L"] + 1.6
        s.width = x - 1.6
        for u in units:                          # centre the row
            u["x"] -= s.width / 2
        s.gnets = sorted({u["g"] for u in units})
        s.sdnets = sorted({n for u in units for n in (u["s"], u["d"])})
        s.top = W + 1.2 + TRK * (len(s.gnets) - 1) + 0.4
        s.bot = -1.0 - TRK * (len(s.sdnets) - 1)

    def draw(s, ly, y0):
        W = s.W
        imp = "Nimp" if s.typ == "n" else "Pimp"
        s.y0 = y0
        s.tracks = {}                            # net -> list of (y_lo, xs of vias)
        gy = {n: y0 + W + 1.2 + TRK * k for k, n in enumerate(s.gnets)}
        sy = {n: y0 - 1.0 - TRK * k for k, n in enumerate(s.sdnets)}
        gx, sx = {n: [] for n in s.gnets}, {n: [] for n in s.sdnets}
        for u in s.units:
            x, L = u["x"], u["L"]
            ly.rect("Oxide", x - 0.6, y0, x + L + 0.6, y0 + W)
            ly.rect("Poly", x, y0 - 0.2, x + L, y0 + W + 0.4)
            cx = x + L / 2
            ly.rect("Poly", cx - 0.3, y0 + W + 0.4, cx + 0.3, y0 + W + 1.0)
            ly.cut("Cont", cx, y0 + W + 0.7)
            ty = gy[u["g"]]
            ly.rect("Metal1", cx - 0.2, y0 + W + 0.5, cx + 0.2, ty + 0.4)
            ly.cut("Via1", cx, ty + 0.2)
            gx[u["g"]].append(cx)
            # S on the left, D on the right (swapped if u["flip"])
            left, right = (u["d"], u["s"]) if u.get("flip") else (u["s"], u["d"])
            for net, xc in ((left, x - 0.3), (right, x + L + 0.3)):
                nc = max(1, int((W - 0.4) / 0.4 + 1e-6) + 1)
                for k in range(nc):
                    ly.cut("Cont", xc, y0 + 0.3 + 0.4 * k)
                ty = sy[net]
                ly.rect("Metal1", xc - 0.2, ty, xc + 0.2, y0 + W - 0.1)
                ly.cut("Via1", xc, ty + 0.2)
                sx[net].append(xc)
        xl = min(u["x"] for u in s.units) - 0.8
        xr = max(u["x"] + u["L"] for u in s.units) + 0.8
        ly.rect(imp, xl, y0 - 0.2, xr, y0 + W + 0.2)
        for n, xs in gx.items():
            s.tracks.setdefault(n, []).append([gy[n], min(xs), max(xs)])
        for n, xs in sx.items():
            s.tracks.setdefault(n, []).append([sy[n], min(xs), max(xs)])
        s.xl, s.xr = xl, xr


# ------------------------------------------------------------------ pools
def cc_order(group):
    """group: list of (dev, m). Low-multiplicity devices in the middle, others mirrored around them."""
    group = sorted(group, key=lambda t: t[1])
    left, right, centre = [], [], []
    for dev, m in group:
        h = m // 2
        if m % 2:
            centre.append(dev)
        for k in range(h):
            (left if k % 2 == 0 else left).append(dev)
            right.append(dev)
    # interleave mirrored halves: left reversed + centre + right
    return list(reversed(left)) + centre + right


class Pool:
    def __init__(s, name, typ, W, rows_spec, supply, dummyL=None):
        """rows_spec: list of list of units (without dummies)."""
        s.name, s.typ, s.W, s.supply = name, typ, W, supply
        rows = []
        Lmax = max(u["L"] for r in rows_spec for u in r)
        dL = dummyL or Lmax
        mk = lambda L: dict(dev="DUM", g=supply, s=supply, d=supply, L=L, W=W)
        nmax = max(len(r) for r in rows_spec)
        for r in rows_spec:
            L0 = r[0]["L"] if not dummyL else dummyL
            rows.append([mk(L0)] + r + [mk(L0)])
        wmax = max(sum(u["L"] + 1.6 for u in r) for r in rows)
        ndum = max(3, int(wmax / (dL + 1.6)))
        s.rows = [Row([mk(dL) for _ in range(ndum)], typ, W, name + "_dtop")] + \
                 [Row(r, typ, W, f"{name}_r{k}") for k, r in enumerate(rows)] + \
                 [Row([mk(dL) for _ in range(ndum)], typ, W, name + "_dbot")]
        s.rows.reverse()  # draw bottom-up: last row spec ends at the bottom

    def draw(s, ly, ybase):
        y = ybase
        timp = "Pimp" if s.typ == "n" else "Nimp"
        for i, r in enumerate(s.rows):
            y0 = y - r.bot
            r.draw(ly, y0)
            y = y0 + r.top + 0.5
            if i < len(s.rows) - 1:            # well/substrate tap strip between rows (latch-up rule 13A)
                ty = y
                xl, xr = r.xl + 0.2, r.xr - 0.2
                ly.rect("Oxide", xl, ty, xr, ty + 0.6)
                ly.rect(timp, xl - 0.2, ty - 0.2, xr + 0.2, ty + 0.8)
                ly.rect("Metal1", xl + 0.1, ty + 0.1, xr - 0.1, ty + 0.5)
                for k in range(int((xr - xl - 0.4) / 0.6)):
                    ly.cut("Cont", xl + 0.3 + 0.6 * k, ty + 0.3)
                vx = [xl + 0.4 + 2.0 * k for k in range(int((xr - xl - 0.8) / 2.0) + 1)]
                for x in vx:
                    ly.cut("Via1", x, ty + 0.3)
                r.tracks.setdefault(s.supply, []).append([ty + 0.1, min(vx), max(vx)])
                y = ty + 0.6 + 0.8
        s.ylo = ybase; s.yhi = y - 0.5
        s.xlo = min(r.xl for r in s.rows) - 0.3; s.xhi = max(r.xr for r in s.rows) + 0.3
        # guard ring (oxide 0.6, implant 1.0, M1 0.4, contacts every 0.6)
        m = 0.9
        x0, y0, x1, y1 = s.xlo - m, s.ylo - m, s.xhi + m, s.yhi + m
        s.ring = (x0, y0, x1, y1)
        rimp = "Pimp" if s.typ == "n" else "Nimp"
        for (a, b, c, d) in ((x0 - 0.6, y0 - 0.6, x1 + 0.6, y0), (x0 - 0.6, y1, x1 + 0.6, y1 + 0.6),
                             (x0 - 0.6, y0, x0, y1), (x1, y0, x1 + 0.6, y1)):
            ly.rect("Oxide", a, b, c, d)
            ly.rect(rimp, a - 0.2, b - 0.2, c + 0.2, d + 0.2)
            if c - a > d - b:
                ly.rect("Metal1", a + 0.1, b + 0.1, c - 0.1, d - 0.1)
            else:                               # vertical sides overlap the horizontal ones (no corner notch)
                ly.rect("Metal1", a + 0.1, b - 0.5, c - 0.1, d + 0.5)
            if c - a > d - b:
                n = int((c - a - 0.4) / 0.6)
                for k in range(n):
                    ly.cut("Cont", a + 0.5 + 0.6 * k, (b + d) / 2)
            else:
                n = int((d - b - 0.4) / 0.6)
                for k in range(n):
                    ly.cut("Cont", (a + c) / 2, b + 0.5 + 0.6 * k)
        if s.typ == "p":
            ly.rect("Nwell", x0 - 1.1, y0 - 1.1, x1 + 1.1, y1 + 1.1)
        s.outer = (x0 - 1.1, y0 - 1.1, x1 + 1.1, y1 + 1.1)


def units(dev, name, m, g, s_, d, W, L):
    return [dict(dev=name, g=g, s=s_, d=d, L=L, W=W) for _ in range(m)]


def build(ref, cell):
    D = ref["devices"]; P = ref["passives"]
    Wn = D["M3"]["wu"]; Wp = D["M1"]["wu"]
    ly = LY()
    # ---------------- pool definitions (bottom to top in the floorplan)
    # gate-net groups (same VGS) -> one row each, common-centroid ordering
    def row_from(group, nets):
        order = cc_order([(n, D[n]["m"]) for n in group if n in D])
        out = []
        mid = len(order) / 2
        for k, n in enumerate(order):
            g, s_, d = nets[n]
            out.append(dict(dev=n, g=g, s=s_, d=d, L=D[n]["l"], W=D[n]["wu"], flip=k < mid))
        return out
    N = {"M3": ("x1", "VSS", "x1"), "M4": ("x1", "VSS", "v1"), "M5": ("v1", "VSS", "x2"), "M10": ("v1", "VSS", "vout"),
         "MB0": ("ibias", "VSS", "ibias"), "MB1": ("ibias", "VSS", "vbp"), "M8": ("ibias", "VSS", "v2"), "M11": ("ibias", "VSS", "vout"),
         "M1": ("vinn", "tail", "x1"), "M2": ("vinp", "tail", "v1"),
         "M0": ("vbp", "VDD", "tail"), "MB2": ("vbp", "VDD", "vbp"), "M12": ("vbp", "VDD", "vout"),
         "M6": ("x2", "VDD", "x2"), "M7": ("x2", "VDD", "v2"), "M9": ("v2", "VDD", "vout")}
    nsea = Pool("NSEA", "n", Wn, [row_from(["M3", "M4"], N), row_from(["M5", "M10"], N),
                                   row_from(["MB0", "MB1", "M8", "M11"], N)], "VSS")
    # input pair: ABBA blocks, rows of <= 8 active units, alternate rows BAAB (2-D common centroid)
    m = D["M1"]["m"]
    blocks = m // 2                              # each ABBA block holds 2 A + 2 B
    rows_in = []
    nb_row = 2
    k = 0
    while k < blocks:
        nb = min(nb_row, blocks - k)
        pat = (["M1", "M2", "M2", "M1"] if len(rows_in) % 2 == 0 else ["M2", "M1", "M1", "M2"]) * nb
        rows_in.append([dict(dev=n, g=N[n][0], s=N[n][1], d=N[n][2], L=D[n]["l"], W=D[n]["wu"], flip=j < len(pat) / 2)
                        for j, n in enumerate(pat)])
        k += nb
    Wp = D["M1"]["wu"]
    r1, r2 = rows_in[0], rows_in[1:] if len(rows_in) > 1 else []
    inp = Pool("INPAIR", "p", Wp, rows_in, "VDD")
    psea = Pool("PSEA", "p", D["M6"]["wu"], [row_from(["M6", "M7"], N), row_from(["M9"], N), row_from(["MB2", "M0", "M12"], N)], "VDD")
    pools = [nsea, inp, psea]
    mr, ms = P.get("MR"), P.get("MS")
    rrows = []
    for key, start, end, pre in (("MR", "v1", "xr", "MR"), ("MS", "v2", "xs", "MS")):
        r = P.get(key)
        if not r:
            continue
        chain = []; prev = start
        for k in range(r["nser"]):
            nxt = end if k == r["nser"] - 1 else f"{end}{k}"
            chain.append(dict(dev=f"{pre}{k}", g="VDD", s=prev, d=nxt, L=r["l"], W=r["wu"]))
            prev = nxt
        rrows.append(chain)
    if rrows:
        rpool = Pool("RPOOL", "n", rrows[0][0]["W"], rrows, "VSS", dummyL=0.5)
        pools.insert(0, rpool)
    return finish(ly, pools, P, cell)


def finish(ly, pools, P, cell, LEFT=("vinn", "x1"), order_l=("vinn", "x1"), order_r=("vinp", "v1"),
           pins=("vinp", "vinn", "vout", "ibias", "VDD", "VSS"), always=("xr", "xs", "v2", "vout", "v1"), caps=None, refpath=None,
           trunk_x=None, pairs=()):
    mr, ms = P.get("MR"), P.get("MS")
    # ---------------- draw pools stacked, centred on x = 0
    y = 0.0
    for p in pools:
        p.draw(ly, y)
        gap = 3.0
        y = p.outer[3] + gap - (0 if p.typ == "p" else 0) + 1.0
    # ---------------- nets -> track segments
    segs = {}
    for p in pools:
        for r in p.rows:
            for n, lst in r.tracks.items():
                for t in lst:
                    segs.setdefault(n, []).append(dict(y=t[0], x0=t[1], x1=t[2], pool=p, row=r.name))
    xmin = min(p.outer[0] for p in pools); xmax = max(p.outer[2] for p in pools)
    LEFT = set(LEFT); pins = list(pins)
    glob = sorted(n for n, ss in segs.items() if len({(s["pool"].name) for s in ss}) > 1 or n in pins or n in always)
    left = [n for n in glob if n in LEFT]
    right = [n for n in glob if n not in LEFT]
    # symmetric order for the differential nets: vinn<->vinp, x1<->v1 at mirror positions
    order_r = [n for n in order_r if n in right] + [n for n in right if n not in order_r]
    order_l = [n for n in order_l if n in left] + [n for n in left if n not in order_l]
    trunk = {}
    if trunk_x:      # explicit (e.g. mirror-symmetric, near-axis) trunk positions; several trunks per net allowed
        for n, xs_ in trunk_x.items():
            trunk[n] = list(xs_)
        extra = [n for n in glob if n not in trunk]
        for k, n in enumerate(extra):
            trunk[n] = [xmax + 1.5 + 1.0 * k]
    else:
        for k, n in enumerate(order_l):
            trunk[n] = [xmin - 1.5 - 1.0 * k]
        for k, n in enumerate(order_r):
            trunk[n] = [xmax + 1.5 + 1.0 * k]
    # every track: draw M2 (own span + extension to trunk if global)
    ys = {n: [] for n in trunk}
    netgeo = {}
    def ng(n, lay, length, vias=0):
        d = netgeo.setdefault(n, {"M2_um": 0.0, "M3_um": 0.0, "M4_um": 0.0, "M1_gate_stub_um": 0.0, "via1": 0, "via2": 0, "via3": 0})
        d[lay] += length
        return d
    # balanced differential tracks: within a row both nets of a pair get the same (union) span
    PAIRS = [("vinp", "vinn"), ("v1", "x1"), ("outp", "outn"), ("di_p", "di_n"), ("inp", "inn"), ("xp", "xn")] + list(pairs)
    for a, b in PAIRS:
        for sa in segs.get(a, []):
            for sb in segs.get(b, []):
                if sa["pool"] is sb["pool"] and sa.get("row") == sb.get("row"):
                    lo, hi = min(sa["x0"], sb["x0"]), max(sa["x1"], sb["x1"])
                    sa["x0"] = sb["x0"] = lo; sa["x1"] = sb["x1"] = hi
    for n, ss in segs.items():
        for sg in ss:
            x0, x1 = sg["x0"] - 0.2, sg["x1"] + 0.2
            if n in trunk:
                for xt in trunk[n]:
                    x0, x1 = min(x0, xt - 0.3), max(x1, xt + 0.3)
                    ly.cut("Via2", xt, sg["y"] + 0.2)
                ys[n].append(sg["y"] + 0.2)
            if trunk_x and n in ("VDD", "VSS") and sg["pool"].supply == n:   # reach both guard-ring sides
                x0, x1 = min(x0, sg["pool"].ring[0] - 0.5), max(x1, sg["pool"].ring[2] + 0.5)
            ly.rect("Metal2", x0, sg["y"], x1, sg["y"] + 0.4)
            d = ng(n, "M2_um", x1 - x0)
            ng(f"{sg['pool'].name}:{n}", "M2_um", x1 - x0)
            if n in trunk:
                d["via2"] += 1
            # tie guard rings of the same supply where a supply track crosses the ring side
            if n in ("VDD", "VSS"):
                p = sg["pool"]
                if p.supply == n:
                    for rx in (p.ring[2] + 0.3, p.ring[0] - 0.3):
                        if x0 < rx < x1 and (trunk_x or rx == (p.ring[2] + 0.3 if n in trunk and max(trunk[n]) > 0 else p.ring[0] - 0.3)):
                            ly.cut("Via1", rx, sg["y"] + 0.2)
    # ---------------- MIM capacitors to the right, connected with M4
    xc = max(max(v) for v in trunk.values()) + 4.0
    capy = 0.0
    capconn = []
    if caps is None:
        caps = (("C1", ("xr" if mr else "v1", "vout")), ("C2", ("xs" if ms else "v2", "vout")))
    for cname, (pn, mn) in caps:
        c = P.get(cname, 0)
        if not c:
            continue
        side = round((-0.4 + math.sqrt(0.16 + 4 * c / 1e-15)) / 2 / 0.05) * 0.05   # exact area+fringe
        ly.inst("gpdk180", "mimcap", cname, xc, capy, {"w": side * 1e-6, "l": side * 1e-6})
        # top plate (PLUS, M3 [0.3, side-0.3]) -> via3 -> M4 line at upper part
        yt = capy + side * 0.75
        for k in range(3):
            ly.cut("Via3", xc + side / 2 - 0.5 + 0.5 * k, yt)
        ly.rect("Metal4", trunk[pn][0] - 0.3, yt - 0.3, xc + side / 2 + 0.4, yt + 0.3)
        ly.cut("Via3", trunk[pn][0], yt); ys[pn].append(yt)
        # bottom plate (MINUS, M2 [-0.4, side+0.4]) -> M2 tab -> via2 -> M3 pad -> via3 -> M4 at lower part
        yb = capy + side * 0.25
        ly.rect("Metal2", xc - 1.6, yb - 0.3, xc, yb + 0.3)
        ly.cut("Via2", xc - 1.2, yb); ly.rect("Metal3", xc - 1.5, yb - 0.3, xc - 0.9, yb + 0.3)
        ly.cut("Via3", xc - 1.2, yb)
        ly.rect("Metal4", trunk[mn][0] - 0.3, yb - 0.3, xc - 0.9, yb + 0.3)
        ly.cut("Via3", trunk[mn][0], yb); ys[mn].append(yb)
        capconn.append((cname, side))
        capy += side + 3.0
    # ---------------- trunks (M3 verticals)
    ytop = max(max(p.outer[3] for p in pools), capy) + 1.5
    ybot = min(p.outer[1] for p in pools) - 1.5
    span = {n: (min(ys[n]) - 0.3, max(ys[n]) + 0.3) for n in trunk}
    if trunk_x:   # mirrored trunk pairs get identical vertical extent (equal length)
        for a, b in PAIRS:
            if a in span and b in span:
                u = (min(span[a][0], span[b][0]), max(span[a][1], span[b][1])); span[a] = span[b] = u
    for n, xts in trunk.items():
        lo, hi = span[n]
        if n == "VDD":
            hi = ytop + 4.8
        if n == "VSS":
            lo = ybot - 1.3
        for xt in xts:
            ly.rect("Metal3", xt - 0.3, lo, xt + 0.3, hi)
            ng(n, "M3_um", hi - lo)
        if n in pins:
            ly.label("Metal3", xts[0], (lo + hi) / 2, n)
    # ---------------- M4 supply rings around the block (VSS inner, VDD outer)
    bx0 = min(min(v) for v in trunk.values()) - 2.0; bx1 = xc + max([s for _, s in capconn] + [0]) + 2.0
    def ring4(net, x0, y0, x1, y1, w):
        ly.rect("Metal4", x0, y0, x1, y0 + w); ly.rect("Metal4", x0, y1 - w, x1, y1)
        ly.rect("Metal4", x0, y0, x0 + w, y1); ly.rect("Metal4", x1 - w, y0, x1, y1)
        ly.label("Metal4", (x0 + x1) / 2, y0 + w / 2, net, 0.6)
    ring4("VSS", bx0, ybot - 1.5, bx1, ytop, 1.5)
    ring4("VDD", bx0 - 2.5, ybot - 4.0, bx1 + 2.5, ytop + 2.5 + 1.5 - 0.0 + 1.0, 1.5)
    # via3 from trunks to rings (0.5 um via pitch, inside both trunk and ring band)
    for xs in trunk["VSS"]:
        for yv in (ybot - 0.5, ybot - 1.0):
            ly.cut("Via3", xs, yv)
    for xd in trunk["VDD"]:
        for yv in (ytop + 4.0, ytop + 4.5):
            ly.cut("Via3", xd, yv)
    # ---------------- emit
    path = f"/tmp/claude-1001/-home-arehman/cf990e73-aba1-436f-bb00-9bc675a92e49/scratchpad/lay_{cell}.il"
    hdr = f'let((cv) cv = dbOpenCellViewByType("{LIB}" "{cell}" "layout" "maskLayout" "w")\n'
    open(path, "w").write(hdr + "\n".join(ly.sk) + "\ndbSave(cv) dbClose(cv) t)\n")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import vb
    r = vb.run_skill(path)
    units = []
    for p in pools:
        for rw in p.rows:
            for u in rw.units:
                units.append(dict(pool=p.name, row=rw.name, dev=u["dev"], x=round(u["x"], 3), y=round(rw.y0, 3), L=u["L"], W=rw.W,
                                  g=u["g"], s=u["s"], d=u["d"]))
    # via1 count per net (one per connected unit terminal)
    for p_ in pools:
        for rw in p_.rows:
            for u in rw.units:
                for t in ("g", "s", "d"):
                    ng(u[t], "M2_um", 0.0)["via1"] += 1
    info = dict(netgeo={k: {a: round(b, 3) for a, b in v.items()} for k, v in netgeo.items()}, units=units, rings={p.name: p.ring for p in pools}, typ={p.name: p.typ for p in pools},
                capxy=dict(x=xc, caps=capconn), trunk=trunk, pools={p.name: dict(outer=p.outer, rows=[(r.name, len(r.units), round(r.width, 2)) for r in p.rows]) for p in pools},
                caps=capconn, bbox=(bx0 - 2.5, ybot - 4.0, bx1 + 2.5, ytop + 5.0))
    json.dump(info, open(os.path.join(os.path.dirname(os.path.abspath(refpath or sys.argv[1])), f"layout_{cell}.json"), "w"), indent=1, default=str)
    return r, info



if __name__ == "__main__":
    out, info = build(json.load(open(sys.argv[1])), sys.argv[2])
    print(out); print(json.dumps(info, indent=1, default=str)[:2500])
