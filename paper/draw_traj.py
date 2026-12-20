import json, sys, glob
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
plt.rcParams.update({'mathtext.fontset':'stix','font.family':'STIXGeneral','font.size':7})
R=sys.argv[1]; out=sys.argv[2]
st=json.load(open(glob.glob(f'{R}/runs/S-4_A3_run01*/state.json')[0]))
tr=st['trajectory']
best=max((t for t in tr if t.get('accepted')), key=lambda t:t['step'])['step']
fig,ax=plt.subplots(figsize=(7.16,1.3)); ax.axis('off'); ax.set_xlim(0,4); ax.set_ylim(0,1)
names={0:'NMCF'}
for k,t in enumerate(tr):
    m=t['metrics']; x=k+0.02; w=0.92
    acc=t.get('accepted',True)
    col='#191919' if acc else '#9c9c9c'
    ax.add_patch(FancyBboxPatch((x,0.05),w,0.9,boxstyle='round,pad=0.0,rounding_size=0.04',fc='white',ec=('#257de0' if acc else '#b0b0b0'),lw=1.2))
    title='Initial: NMCF' if k==0 else f'Change {k}: +{t["path"]}'
    ax.text(x+0.04,0.80,title,fontsize=8,weight='bold',color=col)
    ax.text(x+0.04,0.60,f'Gain {m["gain_dB"]:.1f} dB, PM {m["pm_deg"]:.1f}$^\\circ$',color=col)
    ax.text(x+0.04,0.42,f'GBW {m["gbw_MHz"]:.2f} MHz, $P$ {m["power_uW"]:.1f} $\\mu$W',color=col)
    ax.text(x+0.04,0.20,f'FoM {m["fom"]:.0f}'+('  (rejected)' if not acc else ''),color=col,weight='bold' if t['step']==best else 'normal')
    if k<len(tr)-1: ax.annotate('',xy=(k+1.02,0.5),xytext=(x+w,0.5),arrowprops=dict(arrowstyle='->',lw=0.9,color='#666666'))
fig.savefig(out+'.pdf',bbox_inches='tight',pad_inches=0.02); fig.savefig(out+'.png',dpi=200,bbox_inches='tight',pad_inches=0.02)
print([ (t['step'],t.get('path'),t.get('accepted'),round(t['metrics']['fom'])) for t in tr])
