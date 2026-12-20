# ADC10_SKY design log (SKY130, async SAR, downward monotonic switching)

## Setup (2026-10-29)
- New libs ADC10_SKY (blocks) and ADC10_SKY_TB (testbenches), bound to sky130_fd_pr_main (gpdk180 library ADC10_SAR left untouched).
- PDK sky130_release_0.0.4a: nfet_01v8/pfet_01v8 (pcell params fw, l, fingers floats in m), cap_mim_m3__base (MIM, met3 bottom / met4 top, ~2.2 fF/um2),
  ships PVS DRC (Sky130_DRC/sky130_rev_0.0_1.0.drc.pvl, needs $PEGASUS_DRC) and LVS (Sky130_LVS/sky130.lvs.pvl) decks and Quantus data. No std cells.
- Spectre: netlist include "models/sky130.lib.spice" section=tt (spice-lang model); run through virtuoso_bridge SpectreSimulator. MIM instance multiplier is m= (mf only affects mismatch).
- Netlist-level design kit: adc_sky/skynl.py, cells_dig.py, cell_comp.py, cell_bootsw.py, adc_nl.py (Python cells -> Spectre subckts) used to size before drawing.

## Architecture (follows Liu et al., JSSC 2010, at 1 MS/s)
- Fully differential, 10 bit, VDD=VREF=1.8 V, 1 MHz external CLK only (high = sample/track, falling edge starts conversion), no other clock: comparator-driven async loop.
- Top-plate sampling with bootstrapped NMOS switches; bottom plates at VREFP while sampling; DOWNWARD monotonic: after comparison k the cap k (256..1 units, +1 dummy) on the higher side goes VREFP->VREFN. CM falls to 0 V => PMOS-input comparator.
- COMP: two-stage (double-tail): PMOS pre-amp (clocked PMOS tail, PMOS pair, NMOS reset) + NMOS-input latch stage; outputs reset high; VALID = NAND(OUTP, OUTN).
- SAR logic as in the paper: DFF chain clocked by VALID (token), per-bit static flip-flops sampling the comparator output (set-only with feedback), inverter drivers for the bottom plates, output register at EOC.
- Unit cap: MIM 1.5 x 1.5 um = 5.47 fF (sim); 512 units/side = 2.80 pF.

## Netlist-level results (tt, 27 C)
- COMP (w_in 4/0.30, tail 1/0.5): offset ~0 (-0.02 mV, CM 0.9..0), input noise 0.37/0.60/0.62 mV rms (CM 0.9/0.2/0.0), delay 4.8 ns (CM 0.9) .. 0.7 ns (CM<=0.2), 175-215 fJ/decision.
- BOOTSW (M1 3u/0.15, Cb 6x6 MIM): tracking error < 2.5 uV into 1 pF, Vgs(M1) 1.56..1.66 V, hold droop < 0.3 uV.
- DFFR (22 T, TG master/slave, NOR2 reset): verified capture/hold/reset.
- Full async ADC (transistor level, sized WN=0.65/WP=1.0 um digital): DC codes 797/796.4, 170/170.7, 512/512, 997/995.6; EOC 69 ns after CLK falls (6.6 ns per bit).

## Layout generator (2026-10-29)
- lay.py: SKY130 standard-style leaf cell generator (raw geometry: diff/poly/licon/li1/mcon/met1-3, taps+rails, nwell/implants, npc bands) with a spacing-checked 3-layer maze router (rip-up/reroute). Rows: VSS rail y=0, NMOS [0.46,1.11], gate contacts rows 1.385/1.925, PMOS [2.25,3.25], VDD rail y=3.665.
- PDK decks run under PVS 23.10: DRC (Sky130_DRC via $PEGASUS_DRC, 279 checks) and LVS (Sky130_LVS) through adc_sky/pv/run_pv.py (GDS export with the PDK layermap, CDL from the schematic netlist, flattened).
- INV/NAND2/NOR2: DRC clean, LVS MATCH. Flip-flops need strip width 0.70 um to route (DFFR 14.3 x 3.67 um).

## Layout verification status (PDK PVS decks; DRC = 279 PDK rule checks, LVS vs flattened schematic CDL)
| cell | size um | DRC | LVS |
| --- | --- | --- | --- |
| INV / NAND2 / NOR2 / TG / DLY / DLY2 | 1.2x3.7 / 1.7x3.7 / 1.7x3.7 / 1.2x3.7 / 4.3x3.7 / 10.5x3.7 | clean | MATCH |
| DFFR / DFFRQ / DFFN | 14.3x3.7 / 14.3x3.7 / 13.4x3.7 | clean | MATCH |
| CDAC_SW (9 inverter drivers) | 16.7 x 5.0 | clean | MATCH |
| COMP (ABBA common-centroid PMOS pair, latch, resets, VALID NAND) | 23.7 x 8.0 | clean | MATCH |
| SARSLICE / SARSLICE_L / SARCTL / OUTREG | 61.9 / 39.8 / 62.2 / 143.5 x 3.7 | clean | MATCH |
| CDAC (32x16 MIM units, point-symmetric bit assignment) | 84.1 x 47.9 | clean | MATCH |
- LVS note: PDK deck copied (pv/lvs_deck.pvl) + `lvs_reduce_device C -parallel` added in my copy; the MIM instances with m=N are expanded to N unit caps in the source CDL. PDK deck files untouched.
- Block sims from the TB_<block> schematics: COMP offset -0.015..-0.026 mV (CM 0.9..0 V), delay 4.7 ns (CM 0.9) .. 0.65 ns (CM 0), noise 0.43 mV rms (CM 0.9); BOOTSW tracking error < 4.3 uV, settle < 6.2 ns, Vgs 1.56-1.66 V; CDAC bit steps binary within 0.002 %.

## Final results (2026-10-29)
- Transistor-level sine (N=256 coherent, fin 113.3 kHz, noise-free): SNDR 61.9 dB, SFDR 75.7 dB, THD -71.6 dB, ENOB 10.01 (quantisation limited). Ramp (256 pts): INL ~0 (nominal, no mismatch).
- MC (PDK MIM mismatch 1.87 %, noise 0.43 mV, kT/C): max INL 0.71 LSB mean (p95 1.05; <1 in 92 %), max DNL 0.46 mean (p95 0.75; <0.5 in 60 %), ENOB 9.44.
- Power 31.4 uW @1 MS/s (VDD 14.8 uA + VREFP 2.6 uA). EOC 80 ns after CLK falls.
- All 17 block layouts DRC clean / LVS MATCH (fresh regression). Top-level routing not achieved (flat router did not converge) -> floorplans SARLOGIC_FP (3787 um2) and ADC_TOP_FP (14810 um2).

## Status 2026-10-29 ~19:55 (paused by user request)
- Layout COMPLETE: ADC_TOP (186 x 103 um) DRC clean (279 checks) + LVS MATCH (1297 devices); all blocks DRC clean + LVS MATCH. COMP/CDAC post-layout (Quantus) done; COMP offset +0.73 mV (CM 0.9) / ~1.7 mV (CM 0.1).
- Sweeps cancelled (no state lost): cached chunks in sim/TB_ADC_TOP/*_chunk*.npy (ramp 128-pt schematic = done: INL -0.54..+0.52 LSB; sine 128-pt schematic: 4 of 16 chunks done).
- TO RESUME when asked: `cd ~/Cadence_Work/adc_sky && nohup ./resume_sweeps.sh &`  (sweep.py skips cached chunks; order: ramp, sine (schematic), analyze.py, postlay_system.py, post-layout ramp, sine; then `python3 make_report2.py`).
- Report script make_report2.py is written (needs postlay_system.json from the post-layout sweeps -> small script to analyse *pl_codes.npy still to write); figures: results/fig/lay_*.png, timing.png.
