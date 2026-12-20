# Atelier reproduction (CS877): summary

Paper: Shen et al., *Atelier: An Automated Analog Circuit Design Framework via Multiple LLM-Based Agents*, IEEE TCAD 45(1), 2026.

Reproduced headline result: Table IV (opamp design with Atelier-1 / Atelier-3 on spec sets S-1..S-5), plus transistor mapping and layout (Tables V/VI, Fig. 6/9) and the comparator flow (Tables VII/VIII).

Agents: Claude Opus 5.5 (`claude-opus-5-5`, headless `claude -p`, no tools, fresh context per call). Simulator: Cadence Spectre 23.1. PDK for transistor level: Cadence gpdk180 (1.8 V).

## 1. Behavioral-level opamp design (paper Table IV)

| Spec | Mode | Runs | Success paper | Success ours | Gap | Avg FoM paper | Avg FoM ours (median, sd) | Gap | Time paper (min) | Time ours (min) | Gap |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S-1 | Atelier-1 | 10 | 10/10 | 10/10 | +0.00 (+0.0 %) | 597.5 | 2165.7 (1913, 1392) | +1568.21 (+262.5 %) | 3.03 | 1.54 | -1.49 (-49.1 %) |
| S-2 | Atelier-1 | 10 | 10/10 | 10/10 | +0.00 (+0.0 %) | 335.5 | 326.2 (264, 274) | -9.32 (-2.8 %) | 3.05 | 1.56 | -1.49 (-49.0 %) |
| S-3 | Atelier-1 | 10 | 10/10 | 8/10 | -2.00 (-20.0 %) | 680.1 | 1124.5 (935, 712) | +444.42 (+65.3 %) | 3.29 | 1.60 | -1.69 (-51.3 %) |
| S-4 | Atelier-1 | 10 | 8/10 | 10/10 | +2.00 (+25.0 %) | 650.6 | 1393.0 (525, 1429) | +742.40 (+114.1 %) | 3.17 | 1.50 | -1.67 (-52.8 %) |
| S-5 | Atelier-1 | 10 | 8/10 | 6/10 | -2.00 (-25.0 %) | 21367.6 | 13728.9 (8281, 11358) | -7638.74 (-35.7 %) | 3.39 | 1.71 | -1.68 (-49.6 %) |
| S-1 | Atelier-3 | 10 | 10/10 | 10/10 | +0.00 (+0.0 %) | 677.5 | 2680.2 (1214, 2688) | +2002.71 (+295.6 %) | 5.94 | 2.97 | -2.97 (-50.1 %) |
| S-2 | Atelier-3 | 10 | 10/10 | 10/10 | +0.00 (+0.0 %) | 664.3 | 1488.2 (1811, 672) | +823.92 (+124.0 %) | 6.00 | 3.29 | -2.71 (-45.1 %) |
| S-3 | Atelier-3 | 10 | 10/10 | 10/10 | +0.00 (+0.0 %) | 830.2 | 2799.9 (2825, 1653) | +1969.72 (+237.3 %) | 5.58 | 3.36 | -2.22 (-39.9 %) |
| S-4 | Atelier-3 | 10 | 10/10 | 10/10 | +0.00 (+0.0 %) | 850.9 | 4092.7 (3600, 3340) | +3241.84 (+381.0 %) | 5.89 | 3.04 | -2.85 (-48.5 %) |
| S-5 | Atelier-3 | 10 | 10/10 | 9/10 | -1.00 (-10.0 %) | 24133.5 | 50764.5 (34116, 33308) | +26631.03 (+110.3 %) | 6.82 | 3.88 | -2.94 (-43.0 %) |

Success = all four behavioral constraints met (Gain, GBW, PM, Power), as in the paper's design prompt (Fig. 7), plus a closed-loop stability check we added (see section 5). FoM = GBW[MHz]*CL[pF]/Power[mW], averaged over successful runs. Time = wall clock per run from the first agent call to the final decision (2 runs in parallel, 16-core VM).

Final topologies chosen by the agents (all runs): `C(v2,vout) ; GM(v1->vout,-) ; RC(v1,vout)` x42; `GM(v1->vout,-) ; RC(v1,vout) ; RC(v2,vout)` x8; `GM(v1->vout,-) ; RC(v1,vout) ; RC(v2,vout) ; RC(v2,0)` x8; `C(v1,vout) ; C(v2,vout) ; GM(v1->vout,-)` x7; `DFC(v2) ; GM(vin->vout,+) ; RC(v1,vout)` x6; `C(v1,vout) ; C(v2,vout) ; GM(v1->vout,-) ; RC(v2,0)` x5; `C(v1,vout) ; DFC(v2) ; GM(vin->vout,+)` x3; `C(v1,vout) ; GM(v1->vout,-) ; RC(v2,vout)` x2; `GM(v1->vout,-) ; RC(v2,0) ; RC(v1,vout) ; RC(v2,vout)` x2; `C(v1,vout) ; DFC(v2) ; GM(vin->vout,+) ; RC(v2,0)` x2; `C(v2,vout) ; GM(v1->vout,-) ; RC(v1,vout) ; RC(v2,0)` x2; `DFC(v2) ; GM(vin->vout,+) ; RC(v2,0) ; RC(v1,vout)` x2; `DFC(v2) ; GM(vin->vout,+) ; RC(v1,vout) ; RC(v2,vout)` x2; `DFC(v2) ; GM(vin->vout,+) ; RC(v2,0) ; RC(v1,vout) ; RC(v2,vout)` x2; `GM(v1->vout,-) ; RC(v2,vout) ; RC(v1,vout)` x1; `GM(v1->vout,-) ; RC(v1,vout) ; RC(v2,0) ; RC(v2,vout)` x1; `C(v1,vout) ; GM(v1->vout,-) ; RC(v2,vout) ; RC(v2,0)` x1; `C(v2,vout) ; GM(v1->vout,-) ; RC(v2,0) ; RC(v1,vout)` x1; `DFC(v2) ; GM(vin->vout,+) ; RC(v2,0) ; RC(v1,vout) ; C(v2,vout)` x1; `DFC(v2) ; GM(vin->vout,+) ; RC(v1,vout) ; RC(v2,vout) ; RC(v2,0)` x1; `DFC(v2) ; GM(vin->vout,+) ; RC(v1,vout) ; RC(v2,0)` x1.

The best Atelier-3 S-4 design (run 01, FoM 9043) is NMCF + RC(v1,vout) + RC(v2,vout): the same topology the paper reports for its best S-4 opamp (Fig. 6(c)).

## 2. Transistor mapping, layout and post-layout (paper Tables V and VI, S-4)

| Design | Gain (dB) | GBW (MHz) | PM (deg) | Power (uW) | Offset (uV) | Noise @1kHz (nV/rtHz) | Area (um^2) | FoM |
|---|---|---|---|---|---|---|---|---|
| Spec S-4 | >85 | >0.7 | >55 | <50 | <3000 | <500 | <250 | max |
| Paper Atelier-3, transistor (Table V) | 102.3 | 7.569 | 66.5 | 36.5 | 95.11 | 146.3 | 49.8 | 2075.9 |
| Paper Atelier-3, post-layout (Table VI) | 103.4 | 7.513 | 64.2 | 39.0 | 58.23 | 146.3 | - | 1928.9 |
| Ours, schematic, TT | 94.6 | 0.812 | 87.2 | 8.46 | 240.3 | 315.9 | 36.6 | 960.5 |
| Ours, post-layout (Quantus RC), TT | 94.6 | 0.811 | 85.7 | 8.46 | 240.5 | 315.9 | 36.6 | 958.8 |

Corners (SS/FF/SF/FS) and Monte Carlo, ours:

| Corner | Gain sch / pex | GBW sch / pex | PM sch / pex | Power sch / pex | Offset sch / pex | Noise sch / pex | FoM sch / pex | pass (pex) |
|---|---|---|---|---|---|---|---|---|
| NN | 94.6 / 94.6 | 0.812 / 0.811 | 87.2 / 85.7 | 8.46 / 8.46 | 240 / 240 | 316 / 316 | 960 / 959 | yes |
| SS | 95.7 / 95.7 | 0.777 / 0.775 | 90.1 / 89.1 | 8.31 / 8.31 | 241 / 241 | 330 / 330 | 934 / 932 | yes |
| FF | 93.0 / 93.0 | 0.847 / 0.847 | 84.9 / 83.0 | 8.62 / 8.62 | 251 / 251 | 308 / 308 | 982 / 982 | yes |
| SF | 93.8 / 93.8 | 0.827 / 0.833 | 88.8 / 87.4 | 8.40 / 8.40 | 232 / 233 | 317 / 317 | 985 / 992 | yes |
| FS | 94.8 / 94.8 | 0.806 / 0.788 | 79.8 / 77.4 | 8.53 / 8.53 | 262 / 262 | 321 / 321 | 946 / 924 | yes |

Monte Carlo (gpdk180 mismatch, 200 runs) input offset: schematic sigma 9581 uV, post-layout sigma 7171 uV (gpdk180 applies a fixed 4 mV threshold mismatch to every device, independent of size, so this is a PDK artifact; the paper's Offset column (tens of uV) is a systematic offset, which is what the table above reports).
Unity-gain 10 mV step: schematic settles to 1 % in 0.90 us (0.0 % overshoot); post-layout 3.55 us (11.0 % overshoot).

Verification: schematic check 0 errors / 0 warnings, DRC CLEAN, LVS MATCH.

## 3. Comparator (paper Tables VII/VIII)

| Method | Runs | Success | Avg FoM (fJ) | Avg time (min) |
|---|---|---|---|---|
| Paper Atelier (40 nm) | 10 | 10/10 | -3.27 | 16.93 |
| Ours (gpdk180) | 10 | 0/10 | n/a (no successful run) | 5.52 |

Best design (run 2, StrongARM): Power 130.7 uW, Delay 159.3 ps, Offset 6.50 mV, P*D 20.83 fJ. Paper best (Table VIII): 84.88 uW, 35.18 ps, 4.02 mV, -2.99 fJ.

Final comparator COMP_SA (run 2, reset switches x3 after the first post-layout check), schematic vs post-layout (Quantus RC), same testbench (1 GHz, +/-10 mV, 5 fF loads):

| Corner | Delay sch / pex (ps) | Power sch / pex (uW) | wrong decisions sch / pex (of 8) | P*D sch / pex (fJ) |
|---|---|---|---|---|
| NN | 177 / 407 | 154 / 295 | 0 / 0 | 27.3 / 120.2 |
| SS | 253 / 500 | 148 / 253 | 0 / 8 | 37.6 / 126.4 |
| FF | 139 / 337 | 160 / 318 | 0 / 0 | 22.2 / 107.4 |
| SF | 239 / 500 | 148 / 255 | 0 / 8 | 35.4 / 127.7 |
| FS | 153 / 392 | 158 / 310 | 0 / 0 | 24.3 / 121.7 |

Offset (Pelgrom MC, 40 samples, schematic): sigma 8.89 mV. Layout: DRC clean, LVS match, all differential pairs (inp/inn, dn/dp, outp/outn) routed with identical M2/M3 lengths and via counts. Extracted wiring adds ~15-18 fF per internal/output node (several times the device capacitance), which doubles delay and power post-layout; slow corners (SS, SF) no longer resolve within the 0.5-ns evaluation window.

