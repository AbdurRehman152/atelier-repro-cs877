import csv, json, glob, os, statistics as st, sys
from collections import Counter, defaultdict
from scipy.stats import fisher_exact
R = sys.argv[1]
SPECS = {"S-1":dict(gain_dB=85,gbw_MHz=0.7,pm_deg=55,power_uW=250,CL_pF=10),
 "S-2":dict(gain_dB=110,gbw_MHz=0.7,pm_deg=55,power_uW=250,CL_pF=10),
 "S-3":dict(gain_dB=85,gbw_MHz=5,pm_deg=55,power_uW=250,CL_pF=10),
 "S-4":dict(gain_dB=85,gbw_MHz=0.7,pm_deg=55,power_uW=50,CL_pF=10),
 "S-5":dict(gain_dB=85,gbw_MHz=0.7,pm_deg=55,power_uW=250,CL_pF=1000)}
PAPER = {("S-1","1"):(10,597.5,3.03),("S-2","1"):(10,335.5,3.05),("S-3","1"):(10,680.1,3.29),("S-4","1"):(8,650.6,3.17),("S-5","1"):(8,21367.6,3.39),
 ("S-1","3"):(10,677.5,5.94),("S-2","3"):(10,664.3,6.00),("S-3","3"):(10,830.2,5.58),("S-4","3"):(10,850.9,5.89),("S-5","3"):(10,24133.5,6.82)}
rows = list(csv.DictReader(open(f"{R}/results.csv")))
for r in rows:
    for k in ['gain_dB','gbw_MHz','pm_deg','power_uW','fom','ncv','n_sims','runtime_min','llm_time_min','llm_in_tokens','llm_out_tokens','llm_calls','llm_retries']:
        r[k]=float(r[k]) if r[k]!='' else float('nan')
    r['success']=int(r['success']); r['stable']=r['cl_follower_stable']=='True'
    sd=glob.glob(f"{R}/runs/{r['spec']}_A{r['mode']}_run{int(r['run_id']):02d}*/state.json")
    r['sel']=json.load(open(sd[0]))['selector']['selected_topology'] if sd else '?'
    r['ndesigns']=len(json.load(open(sd[0]))['designs']) if sd else 0
    r['accepted']=sum(1 for t in json.load(open(sd[0]))['trajectory'] if t.get('accepted')) if sd else 0
out={}
def ms(x): return (st.mean(x), st.stdev(x) if len(x)>1 else 0.0)
print("== main table ==")
main=[]
for m in "13":
  for s in SPECS:
    g=[r for r in rows if r['spec']==s and r['mode']==m]; ok=[r for r in g if r['success']]
    fm,fs=ms([r['fom'] for r in ok]); tm,ts=ms([r['runtime_min'] for r in g])
    p=PAPER[(s,m)]
    pf=fisher_exact([[len(ok),10-len(ok)],[p[0],10-p[0]]])[1]
    main.append(dict(spec=s,mode=m,succ=len(ok),paper_succ=p[0],fom_mean=fm,fom_sd=fs,fom_med=st.median([r['fom'] for r in ok]),paper_fom=p[1],t_mean=tm,t_sd=ts,paper_t=p[2],p_fisher=pf,
        tok_in=st.mean([r['llm_in_tokens'] for r in g]),tok_out=st.mean([r['llm_out_tokens'] for r in g]),sims=st.mean([r['n_sims'] for r in g]),
        llm_share=sum(r['llm_time_min'] for r in g)/sum(r['runtime_min'] for r in g),retries=sum(r['llm_retries'] for r in g),calls=st.mean([r['llm_calls'] for r in g]),
        z_fom=(p[1]-fm)/fs if fs else 0))
    print(s,m,main[-1])
out['main']=main
for m in "13":
    g=[r for r in rows if r['mode']==m]; ok=sum(r['success'] for r in g); pp=sum(PAPER[(s,m)][0] for s in SPECS)
    print('mode',m,'ours',ok,'paper',pp,'fisher p',fisher_exact([[ok,50-ok],[pp,50-pp]])[1])
    out[f'fisher_mode{m}']=fisher_exact([[ok,50-ok],[pp,50-pp]])[1]
a1=sum(r['success'] for r in rows if r['mode']=='1'); a3=sum(r['success'] for r in rows if r['mode']=='3')
out['fisher_A1_vs_A3']=fisher_exact([[a1,50-a1],[a3,50-a3]])[1]; print('A1 vs A3 p',out['fisher_A1_vs_A3'])
# FoM within-sd check: how many FoM gaps < 1 sd
print('FoM gaps smaller than 1 sd:',[ (x['spec'],x['mode']) for x in main if abs(x['fom_mean']-x['paper_fom'])<x['fom_sd']])
# failures
print("\n== failures ==")
fails=[]
for r in rows:
    if not r['success']:
        sp=SPECS[r['spec']]; v=[]
        if r['gain_dB']<sp['gain_dB']: v.append(f"gain {r['gain_dB']:.1f}<{sp['gain_dB']}")
        if r['gbw_MHz']<sp['gbw_MHz']: v.append(f"GBW {r['gbw_MHz']:.3f}<{sp['gbw_MHz']}")
        if r['pm_deg']<sp['pm_deg']: v.append(f"PM {r['pm_deg']:.1f}<{sp['pm_deg']}")
        if r['power_uW']>sp['power_uW']: v.append(f"P {r['power_uW']:.0f}>{sp['power_uW']}")
        if not r['stable']: v.append("follower unstable")
        fails.append(dict(case=f"{r['spec']} A-{r['mode']} run {int(r['run_id'])}",sel=r['sel'],topo=r['topology'],ncv=r['ncv'],viol='; '.join(v),gain=r['gain_dB'],gbw=r['gbw_MHz'],pm=r['pm_deg'],p=r['power_uW']))
        print(fails[-1])
out['fails']=fails
# selector choice per spec
print("\n== selector choice by spec ==")
sel={s:dict(Counter(r['sel'] for r in rows if r['spec']==s)) for s in SPECS}; print(sel); out['selector']=sel
print("success by selector choice:",{t:(sum(r['success'] for r in rows if r['sel']==t),sum(1 for r in rows if r['sel']==t)) for t in set(r['sel'] for r in rows)})
out['succ_by_sel']={t:(sum(r['success'] for r in rows if r['sel']==t),sum(1 for r in rows if r['sel']==t)) for t in set(r['sel'] for r in rows)}
# gm/Id sensitivity (rescoring of final designs; power scales 15/g)
print("\n== gm/Id rescoring ==")
sens=[]
for g_ in [10,12.5,15,17.5,20]:
  for m in "13":
    rr=[r for r in rows if r['mode']==m]; succ=0; foms=[]
    for r in rr:
        sp=SPECS[r['spec']]; P=r['power_uW']*15/g_
        ok= r['gain_dB']>sp['gain_dB'] and r['gbw_MHz']>sp['gbw_MHz'] and r['pm_deg']>sp['pm_deg'] and P<sp['power_uW'] and r['stable']
        if ok: succ+=1; foms.append(r['gbw_MHz']*sp['CL_pF']/(P/1000))
    persp={s:(sum(1 for r in rr if r['spec']==s and r['gain_dB']>SPECS[s]['gain_dB'] and r['gbw_MHz']>SPECS[s]['gbw_MHz'] and r['pm_deg']>SPECS[s]['pm_deg'] and r['power_uW']*15/g_<SPECS[s]['power_uW'] and r['stable'])) for s in SPECS}
    # mean ratio ours/paper FoM per spec (over successes)
    ratios=[]
    for s in SPECS:
        f=[r['gbw_MHz']*SPECS[s]['CL_pF']/(r['power_uW']*15/g_/1000) for r in rr if r['spec']==s and r['gain_dB']>SPECS[s]['gain_dB'] and r['gbw_MHz']>SPECS[s]['gbw_MHz'] and r['pm_deg']>SPECS[s]['pm_deg'] and r['power_uW']*15/g_<SPECS[s]['power_uW'] and r['stable']]
        if f: ratios.append(st.mean(f)/PAPER[(s,m)][1])
    sens.append(dict(gmid=g_,mode=m,succ=succ,per_spec=persp,fom_ratio_mean=st.mean(ratios)))
    print(sens[-1])
out['sens']=sens
# cost
print("\n== cost ==")
for m in "13":
    g=[r for r in rows if r['mode']==m]
    c=dict(mode=m,tin=ms([r['llm_in_tokens'] for r in g]),tout=ms([r['llm_out_tokens'] for r in g]),calls=ms([r['llm_calls'] for r in g]),llm_min=ms([r['llm_time_min'] for r in g]),sim_min=ms([r['runtime_min']-r['llm_time_min'] for r in g]),rt=ms([r['runtime_min'] for r in g]),retries=sum(r['llm_retries'] for r in g),sims=st.mean([r['n_sims'] for r in g]))
    out[f'cost{m}']=c; print(c)
out['tokens_total']=(sum(r['llm_in_tokens'] for r in rows),sum(r['llm_out_tokens'] for r in rows))
# modification behaviour A3: number of accepted modifications / backtracks
print("\n== A3 modification behaviour ==")
for s in SPECS:
    g=[r for r in rows if r['spec']==s and r['mode']=='3']
    print(s,'designs',Counter(r['ndesigns'] for r in g),'accepted steps',Counter(r['accepted'] for r in g))
out['a3_designs']={s:dict(Counter(r['ndesigns'] for r in rows if r['spec']==s and r['mode']=='3')) for s in SPECS}
out['a3_accepted']={s:dict(Counter(r['accepted'] for r in rows if r['spec']==s and r['mode']=='3')) for s in SPECS}
# comparator
cr=list(csv.DictReader(open(f"{R}/results_comparator.csv")))
out['comp']=dict(delay=ms([float(r['delay_ps']) for r in cr]),power=ms([float(r['power_uW']) for r in cr]),offset=ms([float(r['offset_mV']) for r in cr]),rt=ms([float(r['runtime_min']) for r in cr]),topo=dict(Counter(r['topology'] for r in cr)),best_delay=min(float(r['delay_ps']) for r in cr))
print('\ncomp',out['comp'])
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'analysis.json'),'w'),indent=1,default=str)
