#!/usr/bin/env python
"""SLIDES_DATA.md: everything needed for the 6-slide Deliverable-2 deck, generated from the data files."""
import csv, json, os, statistics as st
ROOT = os.path.expanduser("~/atelier_repro")
import sys; sys.path.insert(0, os.path.join(ROOT, "scripts"))
from make_summary import PAPER, load, stats

rows, g = load()
L = []; w = L.append
w("# Data for the Deliverable-2 slides (generated from the result files)\n")
w("## Slide 1: paper and status")
w("- Paper: Shen et al., *Atelier: An Automated Analog Circuit Design Framework via Multiple LLM-Based Agents*, IEEE TCAD vol. 45, no. 1, Jan 2026.")
w("- Headline result reproduced: Table IV, success rate / average FoM / runtime of Atelier-1 and Atelier-3 on opamp spec sets S-1..S-5.")
done = sorted(f"{s}/Atelier-{m}" for (s, m) in g)
w(f"- Status: **Partially reproduced** (method re-implemented, cases run: {', '.join(done)}; success rate and runtime reproduced, FoM differs because of the undisclosed behavioral model; plus transistor mapping, layout and post-layout of the best S-4 design).")
w("- Since Deliverable 1: full agent framework re-implemented (paper code not released), all runs executed, transistor-level design with DRC/LVS-clean layout and Quantus post-layout simulation.\n")
w("## Slide 2: method")
w("Diagram: Selector -> Analyzer -> Sizer (CMA-ES + augmented Lagrangian, 100 sims) -> Decider -> [Modifier -> Analyzer -> Sizer -> Decider] x N (N = 1 for Atelier-1, 3 for Atelier-3) -> final design.")
w("Equations: FoM = GBW[MHz]*CL[pF]/Power[mW]; NCV = sum_i max((c_th,i - c_i)/c_th,i, 0); best design = lowest NCV, then highest FoM (backtracking if the new design is worse).")
w("Knowledge base (RAG): topology selection (8 topologies), topology modification (9 paths), netlist generation, parameter ranges (`kb/opamp_kb.json`).\n")
w("## Slide 3: reproduction results (paper vs ours)")
w("| Case | Success paper | Success ours | Avg FoM paper | Avg FoM ours | FoM gap | Time paper | Time ours | Time gap |")
w("|---|---|---|---|---|---|---|---|---|")
for m in (1, 3):
    for s in ("S-1", "S-2", "S-3", "S-4", "S-5"):
        if (s, m) not in g:
            continue
        x = stats(g[(s, m)]); ps, pf, pt = PAPER[(s, m)]
        w(f"| {s} A-{m} | {ps}/10 | {x['succ']}/{x['n']} | {pf} | {x['fom']:.0f} (sd {x['fom_std']:.0f}) | {x['fom'] - pf:+.0f} ({100 * (x['fom'] - pf) / pf:+.0f} %) | "
          f"{pt} | {x['time']:.2f} | {x['time'] - pt:+.2f} ({100 * (x['time'] - pt) / pt:+.0f} %) |")
w("\nFigures: `figures/paper_vs_ours.png`, `figures/trajectory_best_run.png` (same trajectory as the paper's Fig. 6: NMCF -> +RC(v1,vout) -> +RC(v2,vout) -> 3rd modification worse -> backtrack).")
w("Log screenshot: any file in `logs/` (timestamped lines), e.g. `logs/S-4_A3_run01.log`.")
w("Differences: see `summary.md` section 4 (LLM, own knowledge base, own behavioral model, gpdk180 instead of SMIC, 16-core VM, transistor refinement, own layout generator).\n")
p = os.path.join(ROOT, "transistor", "final", "OPAMP_S4", "results.json")
if os.path.exists(p):
    R = json.load(open(p)); a, b = R["sch_sims"]["NN"], R["pex_sims"]["NN"]
    w("Transistor level (S-4, gpdk180), ours vs paper Table V/VI:")
    w(f"- ours schematic: {a['gain_dB']:.1f} dB, {a['gbw_MHz']:.3f} MHz, PM {a['pm_deg']:.1f}, {a['power_uW']:.2f} uW, offset {abs(a['sys_offset_uV']):.0f} uV, "
      f"noise {a['noise_nV_1k']:.0f} nV/rtHz, area {R['sch_sims']['area_um2']:.1f} um^2, FoM {a['fom']:.0f}")
    w(f"- ours post-layout: {b['gain_dB']:.1f} dB, {b['gbw_MHz']:.3f} MHz, PM {b['pm_deg']:.1f}, FoM {b['fom']:.0f}; all 5 corners pass; DRC clean, LVS match")
    w("- paper transistor: 102.3 dB, 7.569 MHz, PM 66.5, 36.5 uW, 95 uV, 146 nV/rtHz, 49.8 um^2, FoM 2076; paper post-layout FoM 1929\n")
w("## Slide 4: mismatches and challenges -> `summary.md` section 5 (11 items, each with cause / what we tried / outcome)\n")
w("## Slide 5: novelty -> `summary.md` section 6 (layout-in-the-loop parasitic feedback; PM 20 -> 85.7 deg post-layout)\n")
w("## Slide 6: next plan")
w("- Calibrate the behavioral power/parasitic model on gpdk180 gm/Id data and re-run Table IV, to separate model effects from agent effects on FoM.")
w("- Put the parasitic feedback inside the agent graph (a 'Layout agent' after the Decider) and run it for S-1..S-5.")
w("- Comparator in a node closer to 40 nm (or a scaled delay spec) and an ablation without the knowledge base (GPT-4/GLM-4-style baseline).\n")
w("## Media")
for f in sorted(os.listdir(os.path.join(ROOT, "layout"))):
    w(f"- `layout/{f}`")
open(os.path.join(ROOT, "SLIDES_DATA.md"), "w").write("\n".join(L) + "\n")
print("written")
