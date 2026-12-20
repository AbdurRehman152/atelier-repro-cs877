#!/usr/bin/env python
"""End-to-end transistor flow for one refined design:
schematic -> symbol (copied from the reference opamp symbol) -> testbench -> Virtuoso (si) netlist ->
nominal + corner + Monte-Carlo + closed-loop step sims on the PDK netlist -> layout -> DRC -> LVS.
Usage: final_flow.py REFINED_JSON CELL CL_pF [stage...]   stages: sch tb sim lay drc lvs (default all)"""
import json, os, re, subprocess, sys, shutil
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser("~/atelier_repro/scripts"))
import tx_opamp as tx, behav, vb
PV = "~/Cadence_Work/ATELIER_REPRO_work/pv"
PY = os.path.expanduser("~/atelier_repro/.venv/bin/python")

ref_path, cell, CL = sys.argv[1], sys.argv[2], float(sys.argv[3])
stages = sys.argv[4:] or ["sch", "tb", "sim", "lay", "drc", "lvs"]
ref = json.load(open(ref_path))
# rebuild devices from the refined physical parameters with the current (layout-aware) mapper
dev, pas = tx.build(ref["refined"]["phys"])
ref["devices"], ref["passives"] = dev, pas
json.dump(ref, open(ref_path, "w"), indent=1, default=str)
OUT = os.path.join(HERE, "final", cell); os.makedirs(OUT, exist_ok=True)
res = json.load(open(os.path.join(OUT, "results.json"))) if os.path.exists(os.path.join(OUT, "results.json")) else {}


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


if "sch" in stages:
    r = sh(f"{PY} -W ignore {HERE}/build_schematic.py {ref_path} {cell}")
    res["schematic_check"] = r.stdout.strip().splitlines()[-1]
    skl = os.path.join(vb.SCR, f"sym_{cell}.il")
    open(skl, "w").write(f'let((s) s=dbOpenCellViewByType("ATELIER_REPRO" "zz_lay_test" "symbol") '
                         f'dbCopyCellView(s "ATELIER_REPRO" "{cell}" "symbol" nil nil t) t)\n')
    res["symbol"] = vb.run_skill(skl)["done"]
    print("schematic:", res["schematic_check"], "symbol:", res["symbol"])

if "tb" in stages:
    r = sh(f"{PY} -W ignore {HERE}/build_tb.py {cell} {CL:g} {pas['Iref']:.4e}")
    res["tb_check"] = r.stdout.strip().splitlines()[-1]
    print("tb:", res["tb_check"])

ND = os.path.join(OUT, "pdknet")
if "sim" in stages:
    if os.environ.get("PEX"):
        ND = os.path.join(OUT, "pexsim")
    os.makedirs(ND, exist_ok=True)
    env = open(os.path.join(HERE, "runs", "pdknet_zz", "si.env")).read().replace("TB_zz_lay_test", f"TB_{cell}")
    open(os.path.join(ND, "si.env"), "w").write(env)
    open(os.path.join(ND, "cds.lib"), "w").write("SOFTINCLUDE ~/Cadence_Work/cds.lib\n")
    r = sh("export CDS_Netlisting_Mode=Analog; si -batch -cdslib cds.lib -command nl", cwd=ND)
    net = open(os.path.join(ND, "netlist")).read()
    PEX = os.environ.get("PEX")
    if PEX:   # post-layout: replace the schematic subckt by the Quantus-extracted one
        net = re.sub(r"subckt %s .*?ends %s" % (cell, cell), open(PEX).read().strip(), net, flags=re.S)
    sims = {}
    for sec in ("NN", "SS", "FF", "SF", "FS"):
        txt = (f'simulator lang=spectre\nglobal 0\ninclude "{tx.MODELS}" section={sec}\n' + net +
               "\nsave vout V0:p\nop1 dc\nac1 ac start=1e-2 stop=1e9 dec=40\nnz (vout 0) noise start=1e3 stop=1e3 iprobe=V1\n")
        base = tx.run(txt, ND, f"sim_{sec}")
        op = tx.psf_values(os.path.join(base + ".raw", "op1.dc")); ac = tx.psf_values(os.path.join(base + ".raw", "ac1.ac"))
        m = behav.ac_metrics(ac["freq"].real, ac["vout"])
        m["power_uW"] = abs(op["V0:p"][0]) * 1.8e6
        m["sys_offset_uV"] = (op["vout"][0] - 0.9) * 1e6
        nz = tx.psf_values(os.path.join(base + ".raw", "nz.noise")); m["noise_nV_1k"] = float(abs(nz["in"][0]) * 1e9)
        m["fom"] = m["gbw_MHz"] * CL / (m["power_uW"] / 1000) if m["gbw_MHz"] > 0 else 0
        sims[sec] = {k: float(v) for k, v in m.items() if isinstance(v, (float, int, np.floating))}
        print(sec, json.dumps({k: round(v, 3) for k, v in sims[sec].items()}))
    # Monte Carlo (PDK mismatch, stat section): input offset of the unity follower
    mc_net = net.replace("RF (vinn vout) resistor r=1G", "RF (vinn vout) resistor r=1")
    txt = (f'simulator lang=spectre\nglobal 0\ninclude "{tx.MODELS}" section=stat\n' + mc_net +
           "\nsave vout\nmc montecarlo numruns=200 seed=11 variations=mismatch savefamilyplots=yes {\n  opm dc\n}\n")
    base = tx.run(txt, ND, "mc")
    vals = []
    for f in sorted(os.listdir(base + ".raw")):
        if "opm" in f:
            d_ = tx.psf_values(os.path.join(base + ".raw", f))
            if "vout" in d_:
                vals.append(d_["vout"][0] - 0.9)
    v = np.array(vals) * 1e6
    sims["MC"] = dict(n=len(v), mean_uV=float(v.mean()), sigma_uV=float(v.std()), max_abs_uV=float(np.abs(v).max()))
    print("MC", sims["MC"])
    # closed-loop unity follower 10 mV step (stability in the time domain)
    st_net = net.replace("RF (vinn vout) resistor r=1G", "RF (vinn vout) resistor r=1").replace(
        "CF (vinn 0) capacitor c=1", "CF (vinn 0) capacitor c=1f").replace(
        "V1 (vinp 0) vsource dc=0.9 mag=1 type=dc", "V1 (vinp 0) vsource type=pulse val0=0.9 val1=0.91 delay=1u rise=1n width=1")
    txt = (f'simulator lang=spectre\nglobal 0\ninclude "{tx.MODELS}" section=NN\n' + st_net + "\nsave vout\ntr tran stop=20u maxstep=10n\n")
    base = tx.run(txt, ND, "step")
    d = tx.psf_values(os.path.join(base + ".raw", "tr.tran.tran"))
    t, y = d["time"].real, d["vout"].real
    fin = y[-1]; pk = y[t > 1e-6].max()
    ts = t[np.where(np.abs(y - fin) > 0.0001)[0][-1]] - 1e-6        # settling to 1 % of 10 mV
    sims["step"] = dict(final_mV=float((fin - 0.9) * 1e3), overshoot_pct=float((pk - fin) / 0.01 * 100), settle_1pct_us=float(ts * 1e6))
    print("step", sims["step"])
    sims["area_um2"] = tx.area_um2(dev, pas)
    res["pex_sims" if PEX else "sch_sims"] = sims

if "lay" in stages:
    r = sh(f"{PY} -W ignore {HERE}/build_layout.py {ref_path} {cell}")
    print(r.stdout[-400:])
LD = os.path.join(OUT, "pv")
if "drc" in stages:
    os.makedirs(LD, exist_ok=True)
    sh(f"{PV}/strmout.sh {cell} {LD}")
    sh(f"{PV}/rundrc.sh {cell} {LD}")
    errs = [l for l in open(os.path.join(LD, f"{cell}.drc.sum")) if "RULECHECK" in l and "Result      0" not in l and "STATISTICS" not in l]
    res["drc_violations"] = errs
    print("DRC:", "CLEAN" if not errs else errs)
if "lvs" in stages:
    sh(f"{PV}/mkcdl.sh {cell} {LD}")
    sh(f"RCDATA=1 {PV}/runlvs.sh {cell} {LD}")
    rep = open(os.path.join(LD, f"{cell}.rep.cls")).read()
    res["lvs"] = re.search(r"Run Result\s*:\s*(\S+)", rep).group(1)
    print("LVS:", res["lvs"])
json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1, default=str)
