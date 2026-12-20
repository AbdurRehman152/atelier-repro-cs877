import sys, gdstk
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
plt.rcParams.update({'mathtext.fontset': 'stix', 'font.family': 'STIXGeneral', 'font.size': 7})
gds, out = sys.argv[1], sys.argv[2]
lib = gdstk.read_gds(gds)
top = [c for c in lib.top_level() if c.name == 'ADC_TOP_V2'][0]
# (layer, datatype): (fill, alpha, edge)  -- light fills on white, drawn bottom to top
L = [((64, 20), '#dff0df', 0.55), ((65, 20), '#7fc97f', 0.55), ((65, 44), '#5a9e5a', 0.55),
     ((66, 20), '#e57373', 0.55), ((67, 20), '#b9b9b9', 0.45), ((68, 20), '#6fa8e6', 0.45),
     ((69, 20), '#d68fd6', 0.45), ((70, 20), '#f5b971', 0.40), ((89, 44), '#c8a07a', 0.55),
     ((71, 20), '#a48ae0', 0.40)]
flat = top.copy('flat').flatten()
by = {}
for p in flat.polygons:
    by.setdefault((p.layer, p.datatype), []).append(p.points)
(x0, y0), (x1, y1) = top.bounding_box()
W, H = x1 - x0, y1 - y0
fig, ax = plt.subplots(figsize=(3.45, 3.45 * H / W * 1.08))
for key, col, a in L:
    if key in by:
        ax.add_collection(PolyCollection(by[key], facecolors=col, edgecolors=col, linewidths=0.15, alpha=a))
# block outlines from the top-level instances
names = {'CDAC': 'CDAC', 'COMP': 'Comp.', 'CDAC_SW': 'Driver', 'BOOTSW': 'Switch', 'SARLOGIC': 'SAR logic'}
for r in top.references:
    (bx0, by0), (bx1, by1) = r.bounding_box()
    ax.add_patch(plt.Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fill=False, ec='#191919', lw=0.5, ls=(0, (3, 2))))
    n = names[r.cell.name]
    if r.cell.name in ('CDAC', 'SARLOGIC'):
        ax.text((bx0 + bx1) / 2, (by0 + by1) / 2, n, ha='center', va='center', fontsize=8,
                bbox=dict(fc='white', ec='none', alpha=0.85, pad=1.2))
    else:  # small row: label in the gap below the row
        ax.text((bx0 + bx1) / 2, by0 - 0.7, n, ha='center', va='top', fontsize=5.8)
# dimension arrows
def dim(p, q, txt, off, horiz):
    ax.annotate('', xy=q, xytext=p, arrowprops=dict(arrowstyle='<->', lw=0.5, color='#191919', shrinkA=0, shrinkB=0))
    m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    if horiz: ax.text(m[0], m[1] + off, txt, ha='center', va='bottom', fontsize=7)
    else: ax.text(m[0] + off, m[1], txt, ha='left', va='center', fontsize=7, rotation=90)
dim((x0, y1 + 4), (x1, y1 + 4), f'{W:.1f} $\\mu$m', 0.6, True)
dim((x1 + 4, y0), (x1 + 4, y1), f'{H:.1f} $\\mu$m', 1.2, False)
ax.set_xlim(x0 - 2, x1 + 12); ax.set_ylim(y0 - 2, y1 + 11)
ax.set_aspect('equal'); ax.axis('off')
fig.savefig(out + '.pdf', bbox_inches='tight', pad_inches=0.01)
fig.savefig(out + '.png', dpi=300, bbox_inches='tight', pad_inches=0.01)
print(W, H, {k: len(v) for k, v in by.items() if k in dict((x[0], 1) for x in L)})
