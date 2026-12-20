import sys, json, subprocess, re, os, numpy as np
sys.path.insert(0,'~/atelier_repro/scripts'); import behav
st = json.load(open('sys.argv[1]'))
cases = []
for d in st['designs']:
    cases.append((d['label'], d['netlist'], d['params']))
for lab, net, vals in cases:
    el = behav.parse_netlist(net)
    w = behav.poles(el, vals, 10, True)
    L = ["simulator lang=spectre","global 0","E0 (vin 0 vs vout) vcvs gain=1","VS (vs 0) vsource dc=0 mag=1",
         *behav._inst_lines(el, vals, ""), "RL (vout 0) resistor r=1e6", "CL (vout 0) capacitor c=10p",
         "pz1 (vout 0) pz iprobe=VS"]
    wd='~/atelier_repro/runs/pzcheck'; os.makedirs(wd,exist_ok=True)
    tag=re.sub(r'\W','_',lab)
    open(f'{wd}/{tag}.scs','w').write("\n".join(L)+"\n")
    subprocess.run(['spectre','-64','-format','psfascii','-raw',f'{wd}/{tag}.raw','=log',f'{wd}/{tag}.log',f'{wd}/{tag}.scs'],stdout=subprocess.DEVNULL)
    print("==",lab, "| python poles (rad/s):", np.round(sorted(w, key=lambda z:-z.real)[:4],1))
    os.system(f"grep -i -A12 'poles' {wd}/{tag}.log | head -16")
