# D3 data pack: two 10-bit SAR ADCs designed by Claude Code + virtuoso-bridge

All paths are relative to `~/d3_adc_pack/` unless they start with `~/Cadence_Work` (original source). Every number is quoted from a result file; the file is named in brackets. Numbers marked **(derived)** are simple arithmetic on file numbers (formula given). Nothing was re-simulated: both ADCs already had dynamic results, so no new Spectre run was needed.

Contents: `sky130/` (main ADC, layout for the paper), `gpdk180/` (earlier ADC), `prompts_adc_window.md` (your prompts, full text).

---------------------------------------------------------------------------------------------------

## 0. What was found

| | SKY130 ADC (main) | gpdk180 ADC (earlier) |
|---|---|---|
| Libraries | `ADC10_SKY` (blocks), `ADC10_SKY_TB` (testbenches) | `ADC10_SAR`, `ADC10_SAR_TB` |
| Top cells | `ADC_TOP` (first), `ADC_TOP_V2` (final: power ring + mirrored switch row), `ADC_TOP_DEMO` (4 Nov copy for the video) | `ADC_TOP` |
| Work folder | `~/Cadence_Work/adc_sky` | `~/Cadence_Work/adc10` |
| Run folders | `adc_sky/pv`, `adc_sky/stockflow`, `adc_sky/sim` | `adc10/pv`, `adc10/sim` |
| Reports | `sky130/ADC10_SKY_report.docx`, `sky130/DESIGN_LOG.md` | `gpdk180/ADC10_SAR_report.docx`, `gpdk180/DESIGN_LOG.md` |
| Dates | 2026-10-29 01:08 to 2026-10-30 ~03:40 (design); verification rework 2026-10-30 15:00-16:52 | 2026-10-27 17:58 to 2026-10-28 ~02:45 |

Other ADC work in `~/Cadence_Work` (`ADC_65nm`, `AI_ADC*_N65`, 28 nm, ICMAC) is NDA/other-PDK work and was **not** touched or included.

---------------------------------------------------------------------------------------------------

# 1. SKY130 10-bit asynchronous SAR ADC (main)

## 1a. Architecture
Fully differential 10-bit charge-redistribution SAR, **1 MS/s**, **VDD = VREFP = 1.8 V**, VREFN = VSS (shared substrate), input common mode 0.9 V, differential range ±1.8 V, LSB = 3.5 mV [`sky130/ADC10_SKY_report.docx` sec. 3; `sky130/DESIGN_LOG.md`]. Follows Liu et al., JSSC 2010 (the 10-bit 50 MS/s monotonic-switching paper you placed in `~/Cadence_Work`), scaled to 1 MS/s.

- **Sampling / switching:** top-plate sampling with two bootstrapped NMOS switches; bottom plates at VREFP while sampling; **downward monotonic** switching: after each comparison the capacitor on the higher side goes VREFP to VSS. The first comparison needs no DAC action, so 9 binary caps + 1 dummy per side give 10 bits.
- **Comparator:** two-stage double-tail, **PMOS-input** (common mode falls to 0 V with downward switching): clocked PMOS tail, PMOS pair, NMOS reset, then NMOS latch stage; outputs reset high; `VALID = NAND(OUTP, OUTN)`.
- **SAR logic:** asynchronous, comparator-driven. Token chain of 10 DFFs clocked by the delayed VALID, per-bit set-only flip-flops sampling the comparator output, inverter drivers (CDAC_SW) for the bottom plates, output register loaded at end of conversion.
- **Clocking:** only an external 1 MHz CLK. Its rising edge fires a one-shot that opens the sampling switch and starts the loop; the loop ends by itself (EOC); sampling then lasts until the next rising edge. Per 1 µs period: sampling 930 ns, hold + conversion 69 ns (6.9 %); EOC 68.8 ns after CLK rise [`sky130/data/timing2.json`].
- **CDAC:** MIM unit capacitor 1.5 × 1.5 µm = **5.47 fF**; 512 units/side = **2.80 pF** (+1 dummy unit, + ring of 100 dummy units whose plates are tied together) [report sec. 3, DESIGN_LOG "Unit cap"; netlist `CDAC` subckt: m = 256..1, `CCD` m=1, `CCR` m=100].

## 1b. Block list, device counts, block diagram
Counts come from the hierarchical CDL of the schematic [`sky130/netlists/ADC_TOP_V2_hier.cdl`, parsed to `sky130/block_device_counts.csv`].

| Block (instances in top) | Function | Own devices |
|---|---|---|
| `BOOTSW` ×2 (XBN, XBP) | bootstrapped sampling switch | 5 nfet + 4 pfet + 1 MIM boot cap (6×6 µm) |
| `CDAC` ×2 (XDN, XDP) | binary MIM array | 612 MIM units each (512 + 100 dummy ring) |
| `CDAC_SW` ×2 (XWN, XWP) | 9 inverter drivers for bottom plates | 9 nfet + 9 pfet |
| `COMP` ×1 (XCMP) | two-stage PMOS-input comparator + clock inverter + VALID NAND | 12 nfet + 14 pfet (incl. INV and NAND2) |
| `SARLOGIC` ×1 (XSAR) | SAR controller, 10 bit slices, output register | 598 nfet + 598 pfet |
| ... `SARCTL` | one-shot, SR latch, EOC, delays (DLY, DLY2) | 45 + 45 |
| ... `SARSLICE` ×8, `SARSLICE_F` ×1, `SARSLICE_L` ×1 | per-bit token + data flip-flops, NAND/NOR | 46 + 46 each; 45 + 45; 30 + 30 |
| ... `OUTREG` | 10 output DFFN | 110 + 110 |
| **Top total** | | **638 nfet + 638 pfet + 1226 MIM units** (netlist); LVS reports 1297 instances (see 1f) |

Top-level connectivity (from `ADC_TOP_V2` subckt):
```
VINP -> BOOTSW(XBP) -> TOPP -> CDAC(XDP) bottom plates BPL<9:1> <- CDAC_SW(XWP) <- SP<9:1> (SARLOGIC)
VINN -> BOOTSW(XBN) -> TOPN -> CDAC(XDN) bottom plates BNL<9:1> <- CDAC_SW(XWN) <- SN<9:1> (SARLOGIC)
TOPP, TOPN -> COMP (VINP, VINN) ; CKC (SARLOGIC) -> COMP.CK
COMP.OUTP/OUTN -> SARLOGIC (bit flip-flops) ; COMP.VALID -> SARLOGIC (token chain clock, delayed)
SARLOGIC: TRK/TRKB -> both BOOTSW ; D<9:0>, EOC -> outputs ; CLK <- external
CDAC_SW supplies: VREFP, VSS(=VREFN)
```

## 1c. Key sizing
CSV: `sky130/sizing_comparator.csv` (comparator only), `sky130/sizing_all_blocks.csv` (every device of every block). Models are the open-PDK names `nfet_01v8`, `pfet_01v8`, `cap_mim_m3__base`.

Comparator (W/L in µm, m = 1 everywhere) [`sky130/netlists/COMP.cdl`]:

| Role | Devices | W/L |
|---|---|---|
| input pair (PMOS) | MM1, MM2 | 4 / 0.30 |
| clocked tail (PMOS) | MMT1 | 1 / 0.50 |
| tail dummies (PMOS, drain and gate tied to VDD, source on TAIL) | MMD1, MMD2 | 1 / 0.30 |
| 1st-stage reset (NMOS) | MMR1, MMR2 | 1 / 0.15 |
| 2nd-stage input pair (NMOS) | MMI1, MMI2 | 2 / 0.15 |
| 2nd-stage tail (NMOS, CKB) | MMT2 | 3 / 0.15 |
| tail dummies (NMOS, drain and gate tied to VSS, source on TAIL2) | MMDI1, MMDI2 | 0.5 / 0.15 |
| latch NMOS | MMN3, MMN4 | 2 / 0.15 |
| latch PMOS | MMP3, MMP4 | 3 / 0.15 |
| output reset / pre-charge PMOS | MMRS1, MMRS2 (1/0.15); MMRF1, MMRF2 (0.5/0.15) | |
| clock inverter INV, VALID NAND2 | | P 1 / N 0.65, L 0.15 |

Other blocks (from `sky130/sizing_all_blocks.csv`):
- Sampling switch `BOOTSW`: M1 = nfet 3/0.15; boot cap MIM 6×6 µm (`CCB`); other devices 1-2 / 0.15.
- Unit capacitor: MIM 1.5×1.5 µm (5.47 fF, DESIGN_LOG).
- `CDAC_SW` drivers (W µm, L 0.15): bit 9..7: P 1.68 / N 0.84; bit 6, 5: P 2 / N 1; bit 4: P 3 / N 1.5; bit 3: P 4 / N 2; bit 2: P 6 / N 3; bit 1: P 8 / N 4.
- Digital leaf cells: INV/NAND/NOR/TG: N 0.65, P 1.0, L 0.15. **Delay cells:** `DLY` = 4-inverter chain L 0.30 µm (N 0.65 / P 1), `DLY2` = 8-inverter chain L 0.50 µm.

## 1d. Netlists (CDL, auCdl from Virtuoso `si`, PDK model names kept)
`sky130/netlists/COMP.cdl` (comparator + INV + NAND2), `ADC_TOP_V2_hier.cdl` (complete hierarchy, 20 subckts, final top), `SARLOGIC.cdl`, `CDAC.cdl`. Written on 2026-10-30 from `ADC10_SKY/*/schematic` [`~/Cadence_Work/adc_sky/stockflow/si_*/netlist`]. Note: MIM instances use `m=` multipliers (CDAC `CC1` m=256 etc.), and the file uses the `$[cap_mim_m3__base]` model syntax of the PDK CDL.

## 1e. Performance (existing simulations)
Conditions for all rows: **typical corner only (tt, 27 °C, 1.8 V)**, ideal supplies/references/clock, transistor-level `TB_ADC_TOP`, noise-free, no mismatch [`sky130/data/open_issues.json`]. Coherent sine, amplitude 0.88 V per side (1.76 V differential peak), fs = 1 MS/s. Dynamic numbers below were re-computed by me from the raw code files with the project's own FFT method (no window, SNDR = signal / all other bins) and match the stored JSON exactly.

| Item | Schematic | Post-layout (COMP + both CDACs Quantus RC-coupled; rest schematic) | Source |
|---|---|---|---|
| fs / fin | 1 MS/s / 101.56 kHz (M=13, N=128) | 1 MS/s / 109.375 kHz (M=7, N=64) | `data/metrics.json`, `data/metrics_pl.json` |
| SNDR | 61.97 dB | 61.89 dB | same |
| SFDR | 72.83 dB | 69.72 dB | same |
| THD | -69.73 dB | -68.61 dB | same |
| ENOB | 10.03 (quantisation limited, noise-free) | 10.02 | same |
| INL (ramp) | -0.54 .. +0.52 LSB (128 pt) | -0.20 .. +0.85 LSB (32 pt) | same |
| DNL | **not measured**: ramp points are about 4 codes apart; "DNL4" -0.03..+0.97 is a 4-code average, not a DNL; post-layout ramp "DNL" column is only a step between points, not a DNL | | |
| Power | 31.4 µW at 1 MS/s (VDD 14.81 µA + VREFP 2.64 µA; 29.9 to 31.8 µW across three inputs); excludes clock source and I/O | not extracted | `data/power.json` |
| FoM Walden = P/(2^ENOB·fs) | **(derived)** 30.0 fJ/conv-step (ENOB 10.03); 30.2 fJ (post-layout ENOB) | | 31.4 µW / (2^10.03 · 1 MHz) |
| Mismatch + noise (behavioural Monte-Carlo, 60 runs, σ_unit 1.87 %, 0.43 mV comparator noise) | max INL mean 0.71 / p95 1.05 LSB; max DNL mean 0.46 / p95 0.75 LSB; ENOB mean 9.44 (min 9.07); SNDR 58.4 dB | | `data/mc_model.json` |
| FoM with MC ENOB | **(derived)** 45.2 fJ/conv-step (ENOB 9.44) | | |

Caveats to state in the paper: sweeps are only 128-point (schematic) and 64-point (post-layout) because 256-point transistor-level runs exceeded the one-hour Spectre limit [`data/open_issues.json`]; the transistor-level run has no noise and no mismatch, so the 10-bit ENOB is the quantisation limit; the mismatch numbers come from a Python model, not from Spectre Monte-Carlo.

Block results (all typical corner): COMP offset -0.012 mV (schematic) vs +0.74 mV (CM 0.9 V) / +1.70 mV (CM 0.1 V) post-layout; delay at 10 mV: 3.69 ns vs 4.96 ns (CM 0.9), 0.72 vs 0.86 ns (CM 0.1); energy 183 fJ vs 240 fJ per decision [`data/postlay_comp.json`]. CDAC bit steps schematic vs post-layout: bit1 -893.6 / -891.1 mV, bit5 -55.81 / -55.74 mV, bit9 -3.450 / -3.450 mV [`data/postlay_cdac.json`]. BOOTSW tracking error < 4.31 µV, settle ≤ 6.1 ns [`data/blocks_bootsw.json`].
Per-block power: **not found** except comparator energy per decision (above). Quick arithmetic **(derived)**: 10 decisions × 183 fJ × 1 MHz = 1.8 µW, about 6 % of the 31.4 µW.
Corners: **not found** (only tt). Raw data (all small): `sky130/data/sine_codes_schematic_N128.csv`, `fft_schematic_N128.csv`, `sine_codes_postlayout_N64.csv`, `fft_postlayout_N64.csv`, `ramp_codes_*`; figures in `sky130/figures/` (spectrum, INL, timing, DAC waveforms, schematics).

## 1f. Layout, DRC, LVS
- **Final top cell `ADC_TOP_V2`:** GDS bounding box (flattened, includes the VDD/VSS ring) **203.2 × 121.0 µm = 0.0246 mm²** **(derived from GDS: 203.2 × 120.97 µm²)**; report/pv_summary quote 203 × 121 µm. The earlier `ADC_TOP` without the ring is 186.3 × 103.4 µm = 0.0193 mm² [`data/pv_summary.json`].
- **Area split per block** (cell bounding boxes from the GDS; **(derived)** w × h):

| Block | Size (µm) | Area (µm²) | Count |
|---|---|---|---|
| CDAC | 90.1 × 53.07 | 4782 | 2 |
| SARLOGIC | 150.35 × 31.69 | 4765 | 1 |
| BOOTSW | 23.84 × 7.33 | 175 | 2 |
| COMP | 34.94 × 6.57 | 230 | 1 |
| CDAC_SW | 17.09 × 5.67 | 97 | 2 |
| Sum of blocks | | 15 101 (61 % of the 24 581 µm² box); remainder = power ring, routing space and unused area | |

- **DRC:** PVS 23.10-p043 with the PDK deck `Sky130_DRC/sky130_rev_0.0_1.0.drc.pvl` (unmodified): **0 violations, 279 rule checks**, `ADC_TOP_V2` and every other cell (21 cells incl. both tops) [`sky130/DRC_LVS_SUMMARY.md`; `~/Cadence_Work/adc_sky/pv/run_drc_ADC_TOP_V2/drc.sum`].
- **LVS (be careful how you word this):** with the **unmodified PDK deck** `Sky130_LVS/sky130.lvs.pvl` the top level (and `CDAC`) report **MISMATCH**, but only "parameter mismatches" on the capacitors (17 in the top, 9 in CDAC); extraction clean, ERC empty, connectivity matches. With a **copy of the PDK deck plus one added line (`lvs_reduce_device C -parallel`)** the top level and every cell report **MATCH** (1297 vs 1297 instances) [`sky130/DRC_LVS_SUMMARY.md`; `adc_sky/stockflow/all.log`]. Netlist-level count is 1300 (1276 MOS + 24 cap instances) versus 1297 in LVS; the difference of 3 was not analysed.
- History worth mentioning: on 2026-10-30 15:11 you ran LVS yourself, got errors and said the earlier "clean" claim was wrong (pins and the schematic view were missing in the V2 copy). The agent then added pins/schematic and re-ran the stock-deck flow (`stockflow.py`), which is the result above.
- Not done (from `data/open_issues.json`): no whole-chip Quantus run (only COMP + two CDACs extracted); no full guard rings, no separate analog/digital supplies, no decoupling; TOPP/TOPN routes differ by about 30 µm (258 vs 289 µm, `data/balance.json`).

## 1g. Layout files for the paper
- `sky130/ADC_TOP_V2.gds`: top-level layout written by Virtuoso XStream Out (`strmout`) on 2026-10-30 16:52 from `ADC10_SKY/ADC_TOP_V2/layout` with the open-PDK layer map (0 errors, 1 warning about unused colouring option, `adc_sky/pv/ADC_TOP_V2.xstream.log`). I reused this file rather than exporting again because the layout view was last modified at 15:19 that day (before this export), so it is the current layout. SKY130 is an open PDK, so it can be shared.
- `sky130/layermap.txt`: layer/datatype to name table for the 20 layers present (confirmed against the open-PDK `sky130_fd_pr_main.layermap`).
- `sky130/layout_white.png`: **white background, 300 dpi**, light translucent fills, thin outlines, 20 µm scale bar, dashed block outlines with labels, layer legend. Rendered with a small GDS reader + matplotlib (no gdstk/klayout on this machine). The dashed black boxes are cell bounding boxes taken from the GDS hierarchy, so the CDAC boxes include the dummy ring.

## 1h. Process and effort
- **Date and wall clock:** first netlist 2026-10-29 01:08 to final report 2026-10-30 ~03:40 = **about 26.5 h wall-clock**, of which about 4.5 h were post-layout + schematic system sweeps and about 3 h DRC/LVS/Quantus runs [`sky130/data/worktime.json`]. This includes the simulation pause you requested at 2026-10-29 20:04. Follow-up on 2026-10-30 15:00-16:52 (LVS rework) and 2026-11-04 (demo copy `ADC_TOP_DEMO` for the layout video) are separate.
- **Original prompt (verbatim text in `prompts_adc_window.md`, 2026-10-29 01:04):** "now I have added the skywater 130 open source pdk in pdks folder ... design a fully async adc like the one I placed a paper in cadence work folder ... 10 bit 50MS/s SAR ADC but you can design it on 1MS/s BUT SAR LOGIC WOULD BE same ... any comparator better if two stage ... MAKE SURE TO USE MONOTONIC SWITCHING in downward direction previously you used upward make the report as well rest of all commands remains same". The "rest of all commands" refers to the gpdk180 prompts (section 2h), including the permission to proceed without asking.
- **Human interventions (all from `history.jsonl`, none were design edits):**
  1. 01:04 task prompt (above).
  2. 13:10 refinement: conversion must finish early on the rising edge, then sample until next edge; compact layout; common centroid; dummies on both sides of the input pair; look at my comparator schematic/layout for style.
  3. 13:49 pointed at the two-stage comparator picture and told it to use a PMOS-input pair; asked for combined timing in the report.
  4. 13:51 "continue ... you don't need to stop".
  5. 17:06 status question; 17:26 "complete the layout and verify post-layout"; 17:35 "show me the layout".
  6. 20:04 asked to pause simulations (slowing the PC); 20:27 asked to open the layout.
  7. 2026-10-30 00:05 new instructions: VDD/VSS power ring on met3/met4, mirror-balanced DAC-to-switch routing, copy to a V2 cell, write a layout manual, finish simulations and report.
  8. 14:58 (x2) V2 cell had no schematic view; 15:11 you reported LVS failing in your own PVS window; 15:18 pins missing; 15:22 "run DRC and LVS from the PDK deck and check the errors yourself"; 16:50 asked to watch LVS run visibly.
  9. 2026-11-04 16:38 asked for a screen-recorded layout build (video).
- **Tool calls / iterations:** **not found.** The Claude Code transcripts for 27-30 Oct no longer exist (oldest transcript on disk is 2026-11-11), so tool-call counts cannot be recovered. Indirect evidence of iteration: `adc_sky/` holds about 70 generator/debug scripts and about 140 per-cell run folders and files in `pv/`, 20 comparator layout seeds (`results/comp_trials.json`, report "best of about 20 router seeds"), 4 layout generator versions (`lay_v1..v3_backup.py`, `lay.py`).
- **Model:** **not found** for these sessions. `history.jsonl` shows only `/model Sonnet` on 2026-10-21, before the ADC work.
- **Tokens / cost:** **not found.** Reason as above (no `~/.claude/projects/**/*.jsonl` file covers 27 Oct-4 Nov). Sessions identified from `history.jsonl` session ids: `d41dcaa2` (SKY130 design; the same session also did the unrelated 28 Oct assignment/dataset tasks, so even a transcript would mix them), `1d5c0753` (30 Oct LVS rework), `0974ce3c` (4 Nov video).

---------------------------------------------------------------------------------------------------

# 2. gpdk180 10-bit SAR ADC (earlier)

## 2a. Architecture
Fully differential 10-bit charge-redistribution SAR, **1 MS/s from a 16 MHz external clock (synchronous: 16 clocks per conversion)**, VDD = VREFP = 1.8 V, VREFN = VSS, input CM 0.9 V, ±1.8 V differential, LSB 3.5 mV [`gpdk180/ADC10_SAR_report.docx` Table 1; spec in `gpdk180/ADC_SPEC_input_prompt_file.md`].
- Top-plate sampling with own bootstrapped switch (9 transistors + 296 fF boot cap); **upward monotonic** switching (bottom plates at VSS while sampling; lower side raised to VREFP), so comparator common mode rises from 0.9 V toward 1.8 V.
- Comparator: **NMOS-input StrongARM latch + NAND SR latch** (PMOS-input first version was erratic at low CM and dropped).
- SAR logic: synchronous 16-state one-hot ring counter (SAR_RING) + bit registers with capture clocks (SAR_REG) + output register, built from INV/NAND2/NOR2/transmission-gate DFF leaf cells (no std cells in gpdk180). S0 = tracking, comparisons in cycles 2-11, EOC cycle 13.
- CDAC: 512 units/side (9 binary + 1 dummy) of PDK MIM **1.77 × 1.77 µm ≈ 3.8 fF = 1.95 pF per side** (final version; first version 2.06 fF units), 32×16 array + 100-unit dummy ring [`gpdk180/ADC10_SAR_report.docx` sec. 1.3]. The design log says "4 fF" for the same iteration.

## 2b. Blocks, counts, diagram
From the flattened CDL `gpdk180/netlists/ADC_TOP_flat.cdl` (prefix = instance) [`gpdk180/block_device_counts.csv`]:

| Block | Instances | nmos1 | pmos1 | MIM units |
|---|---|---|---|---|
| COMP (XCMP) | 1 | 13 | 10 | 0 |
| BOOTSW (XSWN, XSWP) | 2 | 5 each | 4 each | 1 each (boot cap) |
| CDAC (XCN, XCP) | 2 | 0 | 0 | 612 each (512 + 100 dummies) |
| CDAC_SW (XDN, XDP) | 2 | 9 each | 9 each | 0 |
| SARLOGIC (XSAR) | 1 | 534 | 534 | 0 |
| **Top (derived sum)** | | **575** | **570** | **1226** |

Total **1145 MOS + 1226 MIM units** (netlist, sum of the rows above). The design log quotes 1149 MOS + 1226 MIM = 2375 layout devices from LVS; the 4-device difference between netlist and LVS count was not reconciled.

Diagram: `VINP/VINN -> BOOTSW -> TOPP/TOPN -> CDAC (2x, bottom plates BP/BN<8:0> <- CDAC_SW <- SARLOGIC) ; TOPP/TOPN -> COMP -> SARLOGIC (ring + registers) -> D<9:0>, EOC` (same topology as the SKY130 chip but with a 16 MHz clock and RST pin).

## 2c. Key sizing
CSV: `gpdk180/sizing_comparator.csv`, `gpdk180/sizing_all_blocks_flat.csv` (models `nmos1`, `pmos1`, `mimcap`; MIM size is a cell parameter, taken from the report: 1.77 µm square).
Comparator [`gpdk180/netlists/COMP.cdl`]: input pair NMOS 8 / 0.36 µm (×1 each, MINP/MINN); tail 1 / 1; latch NMOS 8 / 0.18; latch PMOS 12 / 0.18; clock resets 3 / 0.18; SR-latch NMOS 1 / 0.18 and PMOS 1 / 0.18; four dummy devices 4 / 0.36 (MDY1/2 on node Y, MDM1/2 on node X).
Sampling switch: M1 NMOS 24 / 0.18 µm; boot cap 296 fF. Unit cap 1.77 µm MIM. No delay cells (synchronous design).

## 2d. Netlists
`gpdk180/netlists/COMP.cdl`, `ADC_TOP_flat.cdl` (flattened, final top), `BOOTSW.cdl`, `CDAC.cdl`, `DFF.cdl` (source CDL from the schematics, generic gpdk180 names only).

## 2e. Performance (existing simulations)
Typical corner (NN), 27 °C, ideal sources, noise-free, transistor-level `TB_ADC_TOP`, 4 fF-class unit cap version [`gpdk180/data/metrics.json`; I recomputed the FFT from `data/sine_codes_N512.csv`: identical].

| Item | Value | Source |
|---|---|---|
| fs / fin | 1 MS/s / 103.5 kHz (N=512, M=53, 1.76 V diff peak) | `data/metrics.json` |
| SNDR / SFDR / THD | 55.64 dB / 67.51 dB / -66.99 dB | same |
| ENOB | 8.98 bit (spec 9.0 narrowly missed) | same |
| INL (ramp, 256 pt) | -1.23 .. +1.23 LSB (spec 1 missed) | same |
| DNL | **not resolved** (ramp points 4 codes apart; the "DNL" -1.03..+1.97 in the JSON is not a DNL) | report Table 4 |
| Behavioural MC model (300 runs, σ_unit 1 %, 20 fF top parasitic, 0.5 mV comparator noise) | max DNL mean 0.22 / p95 0.39; max INL mean 0.28 / p95 0.43; SNDR 60.3 dB, ENOB 9.76 | `data/mc_model.json` |
| Power | VDD 24.5 µA + VREFP 2.3 µA = 48.3 µW **(derived: 1.8 V × 26.8 µA)**; excludes clock generator and I/O | `data/power_currents.json`, report 3.6 |
| FoM Walden | **(derived)** 95 fJ/conv-step with ENOB 8.98; 55.6 fJ with model ENOB 9.76. The report states "about 52 fJ" which I could not reproduce from these inputs; use my numbers or recompute | |
| COMP | offset -0.9 mV (CM 0.9 V), -0.4 mV (CM 1.7 V); latch delay 1.9 / 1.0 ns at offset + 1.76 mV | `data/comp_post_layout2.txt` (schematic rows) |

Schematic vs post-layout: **Quantus extraction never ran** (the flow stopped at the geometry step). The only post-layout figure is a geometry-based estimate of the comparator: offset -2.4 mV (CM 0.9) and -5.6 mV (CM 1.7), latch delay 3.07 / 1.32 ns [`data/comp_post_layout2.txt`, "layout-estimate" rows]. Corners: **not found** (NN only). Per-block power: **not found**. Raw data: `gpdk180/data/sine_codes_N512.csv`, `fft_N512.csv`, `ramp_codes_256pt.csv`; figures in `gpdk180/figures/`.

## 2f. Layout, DRC, LVS
- `ADC_TOP` GDS bounding box **303.5 × 743.2 µm = 0.2256 mm²** **(derived from `~/Cadence_Work/adc10/pv/ADC_TOP.gds`)**; the report says 303.5 × 743 µm, 0.226 mm² (the design log's "301.5 × 735 = 0.222 mm²" is an earlier figure).
- Per block (GDS cell bounding boxes, **derived**): ADC_CORE 296.0 × 207.2 µm = 0.0613 mm²; SARLOGIC 301.1 × 484.2 µm = 0.1458 mm². Report Table 6 gives: COMP 55.5 × 42, CDAC 103 × 63 (per side), BOOTSW 71.5 × 56 µm. The SAR logic is 65 % of the chip because every leaf cell carries its own guard rings and gpdk180 has no standard cells.
- **DRC: 0 violations in 44 rule checks; LVS: MATCH** (429 nets vs 429 nets, ERC empty) for `ADC_TOP`, and the same for COMP, CDAC, BOOTSW, ADC_CORE, SARLOGIC. **Caveat for the paper:** there is no vendor PVS/Pegasus or usable Assura/Diva deck for gpdk180 on this machine, so the agent wrote its own PVS DRC/LVS decks (`pv/gpdk180_drc.pvl`, `gpdk180_lvs.pvl`) from the numbers in the PDK rule files. They are not a signoff deck (no density, antenna, latch-up rules; MIM capacitor values not compared in LVS) [`gpdk180/DRC_LVS_SUMMARY.md`].
- No GDS or layout PNG is exported for gpdk180 into this pack (the request was SKY130 only); the GDS is at `~/Cadence_Work/adc10/pv/ADC_TOP.gds` and `gpdk180/figures/ADC_TOP_floorplan.png` shows the floorplan.

## 2g. Layout for the paper
SKY130 only (see 1g).

## 2h. Process and effort
- **Date / wall clock:** 2026-10-27 17:58 (first command) to 2026-10-28 ~02:45 (report) = **about 8.8 h**, of which about 4.5 h overlapped with background Spectre sweeps (about 25 s of Spectre per conversion) [`gpdk180/ADC10_SAR_report.docx`, Table 9].
- **Original prompts** (full text in `prompts_adc_window.md`): 2026-10-27 17:59 `Read ADC_SPEC.md and do phase 0` (spec file copied to `gpdk180/ADC_SPEC_input_prompt_file.md`); 18:50 the "go autonomous" prompt (do not ask for permission at each step, make a working ADC, simulate it, spectrum analysis, report, clean wired schematics and symbols, full layout with common centroid, own wells/guard rings, post-layout of comparator first, then DAC, "you can take as much time as you want").
- **Human interventions:** (1) 18:08 capacitor choice: use the minimum-value capacitor and top-plate sampling with monotonic switching (halves the array to 512C); (2) 18:10 "go with option 2, MIM cap about 2 fF, move to phase 1"; (3) 18:16 "I closed the dialog, continue" (a Virtuoso dialog blocked the bridge); (4) 18:50 switch to full autonomy; (5) 23:50 added instructions: use the ADC lab toolkit report format, include timing waveforms, spectrum, INL/DNL, make layout compact, find root cause if post-layout differs, report total time. No design edits by hand. The agent found and fixed its own bugs (comparator end-dummy offset of +15 mV, OUTP lane asymmetry 25 vs 12 fF, 2 fF to 4 fF unit cap redesign) [`gpdk180/DESIGN_LOG.md`].
- **Tool calls, model, tokens, cost:** **not found** (transcripts for 27-28 Oct no longer on disk; session id `3a39720b` from `history.jsonl`; the model for that session is not recorded).

---------------------------------------------------------------------------------------------------

# 3. Things you should know before using these numbers in the report

1. SKY130 SNDR 62 dB / ENOB 10.03 is **noise-free and mismatch-free**, typical corner only, from a 128-point FFT; the behavioural Monte-Carlo estimate is ENOB 9.44.
2. The SKY130 LVS is MATCH only with a deck copy that reduces parallel capacitors; with the untouched PDK deck the top-level LVS still reports 17 capacitor parameter mismatches (connectivity matches). The gpdk180 DRC/LVS use agent-written decks, not a vendor deck.
3. Process effort (tool calls, tokens, cost, model) could not be recovered for the ADC sessions because their transcripts are gone; only wall-clock, prompts and interventions are available. If you need token numbers, the only option is to say "not logged".
4. Two small inconsistencies are flagged in the text: gpdk180 report FoM (52 fJ vs 55.6 fJ recomputed), and device counts (netlist vs LVS) for both ADCs.
5. SKY130 `ADC_TOP_V2` area (0.0246 mm²) includes a power ring; the pre-ring `ADC_TOP` is 0.0193 mm².
