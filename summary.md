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

## 4. How this setup differs from the paper, and the expected effect

| # | Paper | This reproduction | Expected effect on the numbers |
|---|---|---|---|
| 1 | LLM: GLM-4 | Claude Opus 5.5 (headless `claude -p`, no tools, new context per agent call) | A stronger general LLM: fewer format/self-reflection retries (logged per run in `results.csv`), possibly better topology choices. Does not change the optimizer. |
| 2 | Knowledge base distilled by an LLM from 12 papers (60 k tokens), checked by designers; not released | Written for this project from the paper's description and standard literature (`kb/opamp_kb.json`, 8 topologies, 9 modification paths). NGRNMC/RNMC replaced by NMCNR/IAC because they need a reversed second-stage polarity | Topology space differs slightly; the agents almost always converge to NMCF + nulling-resistor paths, as in the paper's own example (Fig. 6). |
| 3 | Behavioral model details (parasitics, power model, ranges) not published | Stage = VCCS gm with Ro = A/gm, input gate cap CIN = gm/(2*pi*fT(A)), output cap COUT, fT(A) = min(5 GHz, 2e12/A^2); Power = 1.8 V * sum(k*gm/15) (gm/Id = 15, k = 2 for differential and non-inverting stages); ranges gm 1e-6..1e-2 S, A 10..300, C 0.1..5 pF, R 100..1 M | **Main reason our behavioral FoM is 2-4x the paper's.** FoM is inversely proportional to the power model: with gm/Id = 10 instead of 15 every FoM would drop by 1/3. Absolute FoM values are therefore model-dependent; success rate and runtime are comparable, FoM ratios between runs/modes are meaningful. |
| 4 | SMIC 180 nm (opamps), SMIC 40 nm (comparator) | Cadence gpdk180 for both | Comparator: 180 nm cannot reach the 40-nm delay target (100 ps at 1 GHz); see section 6. |
| 5 | Simulator: Spectre, unspecified testbench | Spectre 23.1; behavioral AC 1 mHz..10 GHz; PM = worst wrapped PM over all unity crossings **plus** a closed-loop (unity-follower) pole check, validated against Spectre `pz` | Stricter than a plain Bode PM: designs whose follower is unstable are rejected (the paper does not describe such a check). |
| 6 | Runtime on 2x64-core Xeon | 16-core VM, 2 runs in parallel, max 2 Spectre jobs; candidates of one CMA-ES generation share one Spectre run | Our runs are ~2x faster than the paper's; LLM latency dominates (96 % of the measured runtime on average; 21 self-reflection retries in 60 runs so far). Part of the S-2/S-3/S-5 runs overlapped with the comparator campaign (slower). |
| 7 | 10 runs per case | 10 runs per case (S-3/S-5 Atelier-3 see table) | Same statistics. Standard deviations of FoM across runs are reported; they are large (CMA-ES seed + topology choice), so FoM gaps smaller than ~1 sd are not significant. |
| 8 | Transistor mapping: gm/Id lookup only | gm/Id lookup, then a <=100-simulation transistor-level refinement (same CMA-ES/AL optimizer), corner-robust and (after the first layout) parasitic-aware | Needed: the pure mapping had PM = -36 deg (section 5). Our transistor design meets all specs at all corners and post-layout, but with lower FoM than the paper's nominal-only design. |
| 9 | Layout: automatic tool from [17] | Own Python layout generator (unit transistors, pools, guard rings, dummies, common centroid, balanced differential routing), DRC/LVS with a PVS deck translated from the gpdk180 Diva deck, RC extraction with Quantus using a tech file generated from the gpdk180 process stack | Post-layout numbers are not directly comparable to the paper's tool flow, but every step is verified (DRC clean, LVS match). |
| 10 | Offset: not defined | Systematic offset (unity follower) for the spec, like the paper's uV-level values; Monte-Carlo sigma also reported | gpdk180's mismatch model is not area-scaled (fixed 4 mV per device), so MC offset is ~7-10 mV for any opamp in this PDK. |

## 5. Mismatches and challenges (what happened, cause, what was tried, outcome)

1. **PM was meaningless for some feedforward designs.** First debug run: "successful" design with PM = 218 deg whose follower step oscillated. Cause: Bode PM at the last unity crossing does not detect an unstable closed loop (RHP poles) or multiple crossings. Tried: wrapped worst-case PM + closed-loop pole check from the MNA matrices; cross-checked against Spectre `pz` (identical poles). Outcome: unstable designs rejected; kept for all runs.
2. **Optimizer exploited a missing parasitic.** With only output parasitics in the behavioral model, CMA-ES found a UGF of 87 MHz with a 146-kHz closed-loop pole (huge feedforward stage hanging on v1 for free). Cause: the gate capacitance a stage presents to its driving node was not modelled. Tried: added CIN at every stage input and a 180-nm fT(A) law. Outcome: physically plausible designs (e.g. 7.5 MHz at 33 uW, close to the paper's own transistor-level S-4 design). The 6 runs done with the first model were discarded (archived in `runs/_discarded_model_v1`).
3. **Usage limit of the LLM interrupted the campaign twice.** 54 runs failed in the Selector agent (no LLM response). Tried: failed runs archived (`logs/_failed_usage_limit/`), campaign restarted; runs are independent so this does not bias results.
4. **Raw gm/Id mapping was not a working opamp.** gm/Id mapping of the best behavioral design gave PM = -36 deg (and 805 nV/rtHz noise for another design). Cause: real transistors add poles/zeros and flicker noise the behavioral model ignores. Tried: 100-sim transistor-level refinement with the full spec set (incl. noise, offset, area). Outcome: all specs met.
5. **Process corners broke the first transistor design.** Nominal FoM 4873, but PM = -33 deg at SF and -11 deg at FS. Cause: the push-pull feedforward balance (PMOS via v2 vs NMOS via v1) depends on the N/P ratio. Tried: corner-robust refinement (worst case of NN/SS/FF/SF/FS). Outcome: robust design (FoM 1400), but see 6.
6. **Post-layout PM collapse (91 -> 20 deg).** Cause found by removing parasitics one net at a time: 16 fF of wiring capacitance on node v2 (stage-2 output, whose compensation cap was only 90 fF). Tried: parasitic-aware refinement (node caps ~1.5x the extracted values) warm-started from the robust design; re-layout, re-extraction. Outcome: post-layout within 2 deg of schematic at all corners (FoM 959 post-layout).
7. **No usable DRC/LVS/RC decks for gpdk180.** Diva not available on the VM, Assura not installed, the 2008 RC tech file not readable by Quantus 23.1. Tried: translated the vendor Diva rules to PVS (validated with clean pcells and an injected-violation cell: 16/16 markers, 0 false); generated a new qrcTechFile with Techgen from an ICT built from the PDK's own process stack, compiled with a layer map. Outcome: full DRC/LVS/RC flow works; noted as our own translation (not an official deck).
8. **PDK netlisting pitfalls.** gpdk180 `nmos1/pmos1` default to as=ad=1u (m^2), which froze the first comparator simulations; MIM caps netlist as area+perimeter (6 % below the ideal value at first). Tried: always pass junction geometry (CDF rule), size MIM from the exact area+fringe formula, verify every hand netlist against Virtuoso's own `si` netlist (matching to <1 %).
9. **gpdk180 mismatch is not area-scaled**, so offset Monte Carlo cannot guide sizing. Tried: explicit Pelgrom gate-offset sources (A_VT = 5 mV*um) in the comparator sizing loop; PDK MC still reported.
10. **Comparator spec infeasible in 180 nm.** Best delay ~150-180 ps at 10 mV with P ~100-170 uW, spec 100 ps / 100 uW (set for 40 nm, where FO4 delay is ~4x smaller). Outcome: 0/10 success, reported as a technology mismatch with the delay/power trade-off data.
11. **Comparator memory effect after layout.** Extracted layout made 4 of 8 decisions wrong at every corner (schematic: 0). Isolation (devices only -> works; caps with R shorted -> fails) and a +/-200 mV test showed it was not offset but incomplete reset: ~15-18 fF of wiring per node vs minimum-size reset PMOS. Tried: (a) symmetric near-axis routing (made pair caps equal to 0.05 fF, did not fix it); (b) 100-sim parasitic-aware re-sizing warm-started from run 2 (no candidate resolved correctly); (c) reset switches x3 (all other sizes unchanged). Outcome: correct decisions post-layout at TT/FF/FS, 407 ps / 295 uW at TT; SS/SF fail at 1 GHz. A hand-compact comparator layout (shorter wires) is the remaining fix.
12. **LLM non-responses.** Besides the usage-limit outages, the Sizer/Modifier agents occasionally returned no parsable JSON three times in a row (2 runs); these runs were re-run.
13. **Virtuoso CIW blocked by a modal form** (`simInitEnvWithArgs` opened "Initialize Simulation Environment"). Left for the user; all further Virtuoso work used batch `virtuoso -nograph` and a separate GUI instance on the VM display for screenshots/video.

## 6. Novelty (implemented, preliminary)

**Layout-in-the-loop Decider.** The paper stops at behavioral success and maps/lays out afterwards; challenge 6 shows that a design meeting every schematic spec (all corners) can lose 70 deg of PM after layout. We close the loop: extract (Quantus) -> locate the critical node by parasitic elimination -> feed node-capacitance estimates back into a warm-started, corner-robust refinement. Preliminary result: post-layout PM 20 deg (fail) -> 85.7 deg (pass), FoM 959 post-layout vs 960 schematic.
Closest recent work: AnalogCoder (Lai et al., 2024/AAAI 2025) and ADO-LLM (Yin et al., ICCAD 2024) use LLMs for topology/sizing but evaluate pre-layout only; our addition is the post-layout parasitic feedback into the agent loop.
