#!/usr/bin/env python
"""Simulate the Virtuoso (si) netlist of TB_<cell> with gpdk180 models: op, AC, noise -> metrics.
Usage: sim_pdknet.py NETLIST_DIR CL_pF [section]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/atelier_repro/scripts"))
import tx_opamp as tx, behav
import numpy as np
d, CL = os.path.abspath(sys.argv[1]), float(sys.argv[2]); sec = sys.argv[3] if len(sys.argv) > 3 else "NN"
net = open(os.path.join(d, "netlist")).read()
txt = (f'simulator lang=spectre\nglobal 0\ninclude "{tx.MODELS}" section={sec}\n' + net +
       "\nsave vout V0:p\nop1 dc\nac1 ac start=1e-2 stop=1e9 dec=40\nnz (vout 0) noise start=1e3 stop=1e3 iprobe=V1\n")
base = tx.run(txt, d, f"sim_{sec}")
op = tx.psf_values(os.path.join(base + ".raw", "op1.dc")); ac = tx.psf_values(os.path.join(base + ".raw", "ac1.ac"))
m = behav.ac_metrics(ac["freq"].real, ac["vout"])
m["power_uW"] = abs(op["V0:p"][0]) * 1.8e6
m["sys_offset_uV"] = (op["vout"][0] - 0.9) * 1e6
nz = tx.psf_values(os.path.join(base + ".raw", "nz.noise")); m["noise_nV_1k"] = float(abs(nz["in"][0]) * 1e9)
m["fom"] = m["gbw_MHz"] * CL / (m["power_uW"] / 1000)
print(json.dumps({k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v for k, v in m.items()}))
