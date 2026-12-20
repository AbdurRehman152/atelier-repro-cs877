import json, csv, statistics as st, sys, os
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
R=sys.argv[1]; A=json.load(open(sys.argv[2])); OUT=sys.argv[3]
BLUE='#257de0'; ORANGE='#f47230'; AQUA='#00b894'; INK='#191919'; INK2='#666666'
plt.rcParams.update({'font.family':'STIXGeneral','mathtext.fontset':'stix','font.size':8,'axes.labelsize':8,
 'axes.edgecolor':INK2,'axes.linewidth':0.6,'xtick.color':INK2,'ytick.color':INK2,'xtick.labelcolor':INK,'ytick.labelcolor':INK,
 'axes.grid':True,'grid.color':'#e3e3e3','grid.linewidth':0.5,'axes.axisbelow':True,'legend.frameon':False,'legend.fontsize':7,
 'axes.spines.top':False,'axes.spines.right':False,'savefig.bbox':'tight','savefig.pad_inches':0.02})
W=3.45
specs=['S-1','S-2','S-3','S-4','S-5']
main={(m['spec'],m['mode']):m for m in A['main']}
def bars(ax,vals_p,vals_o,err_o=None,ylabel='',ylim=None,labels=True):
    x=np.arange(5); w=0.36
    ax.bar(x-w/2-0.01,vals_p,w,color=ORANGE,label='Ref. [1]',edgecolor='white',linewidth=0.8)
    ax.bar(x+w/2+0.01,vals_o,w,yerr=err_o,color=BLUE,label='This work',edgecolor='white',linewidth=0.8,
           error_kw=dict(ecolor=INK,elinewidth=0.6,capsize=1.5))
    ax.set_xticks(x); ax.set_xticklabels(specs); ax.set_ylabel(ylabel)
    ax.set_xlim(-0.6,4.6)
    if ylim: ax.set_ylim(*ylim)
# Fig 1: success + runtime, one row of four panels
fig,axs=plt.subplots(1,4,figsize=(W*2,1.9))
for j,m in enumerate('13'):
    ax=axs[j]
    bars(ax,[main[(s,m)]['paper_succ'] for s in specs],[main[(s,m)]['succ'] for s in specs],ylabel='Successful runs (of 10)' if j==0 else '',ylim=(0,11.5))
    ax.set_title(f'({"ab"[j]}) Success, {m}-Mod',fontsize=8,color=INK); ax.set_yticks([0,5,10])
    for k,s in enumerate(specs):
        if main[(s,m)]['succ']<10: ax.text(k+0.19,main[(s,m)]['succ']+0.15,str(main[(s,m)]['succ']),ha='center',va='bottom',fontsize=6.5,color=INK)
        if main[(s,m)]['paper_succ']<10: ax.text(k-0.19,main[(s,m)]['paper_succ']+0.15,str(main[(s,m)]['paper_succ']),ha='center',va='bottom',fontsize=6.5,color=INK)
    ax=axs[2+j]
    bars(ax,[main[(s,m)]['paper_t'] for s in specs],[main[(s,m)]['t_mean'] for s in specs],[main[(s,m)]['t_sd'] for s in specs],ylabel='Runtime per run (min)' if j==0 else '',ylim=(0,7.5))
    ax.set_title(f'({"cd"[j]}) Runtime, {m}-Mod',fontsize=8,color=INK)
for ax in axs: ax.tick_params(axis='x',labelsize=6.5); ax.tick_params(axis='y',labelsize=7)
axs[0].legend(loc='lower left',ncol=2,bbox_to_anchor=(0,1.13))
fig.tight_layout(w_pad=0.8); fig.savefig(f'{OUT}/fig_success_runtime.pdf'); fig.savefig(f'{OUT}/fig_success_runtime.png',dpi=200); plt.close(fig)
# Fig 2: FoM distribution strip
rows=list(csv.DictReader(open(f'{R}/results.csv')))
fig,axs=plt.subplots(1,2,figsize=(W*2,2.2),sharey=True)
rng=np.random.default_rng(0)
for j,m in enumerate('13'):
    ax=axs[j]
    for k,s in enumerate(specs):
        f=[float(r['fom']) for r in rows if r['spec']==s and r['mode']==m and r['success']=='1']
        xs=k+rng.uniform(-0.12,0.12,len(f))
        ax.scatter(xs,f,s=10,color=BLUE,alpha=0.55,linewidths=0,label='This work, each successful run' if k==0 else None)
        ax.scatter([k+0.3],[st.mean(f)],marker='D',s=18,color=BLUE,edgecolor='white',linewidths=0.6,label='This work, mean' if k==0 else None,zorder=3)
        ax.scatter([k-0.3],[main[(s,m)]['paper_fom']],marker='s',s=18,color=ORANGE,edgecolor='white',linewidths=0.6,label='Ref. [1], mean' if k==0 else None,zorder=3)
    ax.set_yscale('log'); ax.set_xticks(range(5)); ax.set_xticklabels(specs); ax.set_title(f'({"ab"[j]}) {m}-Mod',fontsize=8,color=INK)
axs[0].set_ylabel('FoM (MHz·pF/mW, log)')
axs[0].legend(loc='upper left',fontsize=6.5)
fig.tight_layout(); fig.savefig(f'{OUT}/fig_fom_spread.pdf'); fig.savefig(f'{OUT}/fig_fom_spread.png',dpi=200); plt.close(fig)
# Fig 3: gm/Id sensitivity
sens=A['sens']; g=[10,12.5,15,17.5,20]
fig,axs=plt.subplots(1,2,figsize=(W*2,1.75))
for m,c,lab in [('1',BLUE,'1-Mod'),('3',AQUA,'3-Mod')]:
    sc=[x['succ'] for x in sens if x['mode']==m]; fr=[x['fom_ratio_mean'] for x in sens if x['mode']==m]
    axs[0].plot(g,sc,'-o',color=c,lw=2,ms=4,label=lab); axs[1].plot(g,fr,'-o',color=c,lw=2,ms=4,label=lab)
    axs[0].text(20.3,sc[-1],lab,va='center',fontsize=7,color=INK); axs[1].text(20.3,fr[-1],lab,va='center',fontsize=7,color=INK)
axs[0].set_xlabel('Assumed $g_m/I_D$ (V$^{-1}$)'); axs[0].set_ylabel('Successful runs (of 50)'); axs[0].set_ylim(25,52)
axs[1].axhline(1,color=INK2,lw=0.8,ls='--'); axs[1].text(22.3,1.1,'[1]',fontsize=6.5,color=INK2,va='bottom',ha='right')
axs[1].set_xlabel('Assumed $g_m/I_D$ (V$^{-1}$)'); axs[1].set_ylabel('FoM ratio to [1]'); axs[1].set_ylim(0,4.8)
for a in axs: a.axvline(15,color=INK2,lw=0.6,ls=':'); a.set_xlim(9.5,22.5)
axs[0].set_title('(a) Success rate',fontsize=8,color=INK); axs[1].set_title('(b) FoM relative to [1]',fontsize=8,color=INK)
fig.tight_layout(); fig.savefig(f'{OUT}/fig_gmid_sensitivity.pdf'); fig.savefig(f'{OUT}/fig_gmid_sensitivity.png',dpi=200); plt.close(fig)
# Fig 4: post-layout PM v1 vs v2
v1=json.load(open(f'{R}/transistor/final/OPAMP_S4_v1_failed_postlayout/results.json')); v2=json.load(open(f'{R}/transistor/final/OPAMP_S4/results.json'))
cor=['NN','SS','FF','SF','FS']
fig,axs=plt.subplots(1,2,figsize=(W*2,1.65),sharey=True)
for j,(d,t) in enumerate([(v1,'(a) Corner-robust sizing, no layout feedback'),(v2,'(b) After layout-in-the-loop re-sizing')]):
    x=np.arange(5); w=0.36; ax=axs[j]
    ax.bar(x-w/2-0.01,[d['sch_sims'][c]['pm_deg'] for c in cor],w,color=AQUA,label='Schematic',edgecolor='white',linewidth=0.8)
    ax.bar(x+w/2+0.01,[d['pex_sims'][c]['pm_deg'] for c in cor],w,color=BLUE,label='Post-layout (Quantus RC)',edgecolor='white',linewidth=0.8)
    for k,c in enumerate(cor): ax.text(k+0.19,d['pex_sims'][c]['pm_deg']+1.5,f"{d['pex_sims'][c]['pm_deg']:.0f}",ha='center',fontsize=6.5,color=INK)
    ax.axhline(55,color=INK,lw=0.8,ls='--')
    ax.set_xticks(x); ax.set_xticklabels(cor); ax.set_xlabel('Process corner'); ax.set_title(t,fontsize=8,color=INK); ax.set_ylim(0,110)
axs[0].set_ylabel('Phase margin (deg)'); fig.legend(*axs[0].get_legend_handles_labels(),loc='upper center',ncol=2,fontsize=7,bbox_to_anchor=(0.5,1.08))
fig.tight_layout(); fig.savefig(f'{OUT}/fig_postlayout_pm.pdf'); fig.savefig(f'{OUT}/fig_postlayout_pm.png',dpi=200); plt.close(fig)
print('ok')
