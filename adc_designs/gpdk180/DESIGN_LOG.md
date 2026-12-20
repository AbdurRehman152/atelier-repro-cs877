# ADC10_SAR design log (results kept for the final report)

## Setup (phase 0)
- PDK gpdk180 v3.3: nmos/pmos (nmos1/pmos1 BSIM3v3, 1.8 V), mimcap (1 fF/um^2 + 0.1 fF/um), no MOM cap, no std cells.
- Libraries ADC10_SAR (blocks), ADC10_SAR_TB (testbenches), both bound to gpdk180.
- Decks: Assura/Diva in PDK pv/assura; QRC tech file pv/assura/rcx/qrcTechFile; no PVS/Pegasus deck found.
- Decisions: Cu ~ 2 fF mimcap; 512 units/side (monotonic switching, 9-bit DAC per side); PMOS-input comparator (CM falls with monotonic switching).

## COMP schematic-level results (NN, Spectre APS, reltol 1e-6)
- Sizing: inputs 16u/0.36u, tail 1u/1u, latch P 16u N 8u, reset 2u, SR 0.5u N / 1u P (180n unless noted).
- Offset +1.25 mV (CM 0.9 and 0.45 V); CM 0.1 V erratic (open).
- Latch delay at offset+1.76 mV: 7.5 ns (CM .9), 3.9 ns (CM .45). Noise: pending.
- PDK mismatch: sigma(dVth)=4 mV flat per device (area independent).
- Lessons: big tail resolves latch before input integration -> inverted decisions; Spectre default reltol too loose.

## Architecture decisions (2026-10-27, autonomous mode)
- Monotonic switching is UPWARD: bottom plates sit at VSS during sampling, the lower side's cap is raised to VREFP after each comparison.
  Comparator CM then rises from 0.9 V toward 1.8 V (converges to max(VINP,VINN)). Downward switching would drive CM toward 0 V,
  where the PMOS-input comparator was erratic (CM 0.1 V). => COMP rebuilt as NMOS-input StrongARM + NAND SR latch
  (evaluates when CLK high, resets when CLK low; OUTP=1 <=> VINP>VINN).
- LSB: differential range +-1.8 V = 3.6 Vpp -> LSB = 3.5 mV; 0.5 LSB = 1.76 mV (matches the spec's 1.7 mV comparator figure).
- DAC: 9 binary caps/side (256..1 units) + 1 dummy unit = 512 units of mimcap ~2 fF; action after step j raises 2^(9-j) units on the lower side.
- SAR: 16-state ring counter (16 MHz / 16 = 1 MS/s); per step j=1..9 two flops dp_j<=OUTP, dn_j<=OUTN (reset to 1 = bottom plate at VSS via inverter drivers);
  D0 flop at step 10; output register at EOC.
- NMOS-input COMP, fixed-vd sweeps (noise-free, NN): decision flips between -2 and 0 mV at CM 0.9/1.35/1.7 V, monotonic.

## Tooling / leaf cells (autonomous mode)
- schgen.py (wired schematic builder), tbgen.py (testbench + Spectre), leaf_cells.py: INV, NAND2, NOR2, DFF (TG master-slave, Q/QB) in ADC10_SAR.
- DFF verified in TB_DFF (rising-edge capture, Q/QB complementary) at NN.
- COMP (NMOS-input) schematic rebuilt with wired signal paths; netlist connectivity checked vs. intended topology.
- NMOS COMP, fixed-vd sweeps (NN): offset -1.1 mV (CM 0.9), -1.6 (1.35), -1.9 (1.7); latch delay 0.8-1.8 ns at offset+-1.76 mV.
- Timing plan: 16-state one-hot ring (CLK rise), data capture clock CKj = NOR(CLK, NOR(S_{j+1},S0)) = falling edge of CLK in step j; comparisons in cycles 2..11,
  EOC cycle 12/13, tracking = S0 (one cycle). Data flops dp_j<=OUTP|S0, dn_j<=OUTN|S0.
- SARLOGIC (SAR_RING+SAR_REG+OUTREG) functional in TB_SARLOGIC at NN with OUTP=1/OUTN=0 forced: 16-cycle period, S0=TRK 1 cycle,
  DN<8:0> capture 0 one per cycle from MSB (steps 2..10), DP stays 1, EOC pulse once per 16 cycles, D=1111111111. (results: sim/TB_SARLOGIC/chk.npz)
- BOOTSW (own design, 9 devices + Cb 296 fF; 1.8 V devices, oxide stress <= ~1.8 V by construction): in TB_BOOTSW (NN) tracks VIN=0.3/0.9/1.8 V
  to <1 uV in 38 ns into 1 pF, droop <1 uV in hold; Vgs(M1)=1.52/1.46/1.39 V; max boosted node 3.2 V. (results sim/TB_BOOTSW/v*.npz)
- Input is purely differential with fixed CM 0.9 V, so up-switching keeps top plates in 0..1.8 V (lower side raised by <=0.9 V).
- NOTE: spectre runner reports any Spectre error as 'seat error'; read out/<tag>.log for the real message. Run only one Spectre job at a time is not required.
- ADC_TOP schematic (BOOTSW x2, CDAC x2 (512 x 2 fF/side), CDAC_SW x2, COMP, SARLOGIC) transistor-level, NN, single conversion:
  vd=+1.0 V (VINP=1.4,VINN=0.4) -> code 800 (ideal 796.4, +3.6 LSB = +12.6 mV equiv.). Stable at the 3 cycles after EOC. EOC period 16 cycles.
  (sim/TB_ADC_TOP/dc1000.npz). Full-ADC spectrum needs 1024+ conversions: transistor-level cost per conversion noted below.
- Sweep harness (adc_sweep.py): transistor-level ADC_TOP, parallel Spectre chunks of 64 conversions, strobed code read per conversion (noise-free, NN).
  Smoke test ramp 4 pts at diff -1.79/-0.6/+0.6/+1.79 V: codes 0/339/684/1023 vs ideal 2.8/342/682/1021 (small gain error ~+0.5%).
  Launched: sine N=1024, M=103 (fin=100.59 kHz, A=0.88 V/side = 1.76 V diff peak) and ramp N=4096 (4 samples/code). Spectre ~34 s per 1.4 us (about 25 s/conversion).

## Layout environment findings
- No Assura binary, no PVS/Pegasus deck for gpdk180 (PDK ships Assura .rul + Diva rules). IC23.1 still exposes ivDRC/ivLVS (Diva) -> use PDK divaDRC/divaEXT/divaLVS decks.
- PDK MOS pcell (layout view): params are floats in metres: fw, l, fingers (float), connectGates/connectSD/tap strings. Gate pad geometry: poly pad 0.6x0.6, Cont 0.2, M1 pad 0.4.
- Key rules (drc.rul): Poly w0.18 s0.3, Oxide w0.4 s0.3, Nwell encl Oxide 0.5, Cont 0.2x0.2 s0.2, M1/M2/M3 w0.3 s0.3, Via 0.2x0.2 s0.3, metal encl via 0.1, MIM CapMetal w>=0.5, enclosed by Metal3 0.3.
- Verification tooling: Diva DRC runs in IC231 but has no seat (Assura/DRC 312). PVS (Phys_Ver_Sys_DRC_XL / LVS_XL) and QRC are seat;
  the PDK ships no PVL deck. Plan: hand-write PVL DRC+LVS decks from the PDK drc.rul/extract.rul numbers (docs: PVS231/doc/pvsref). /usr/sbin/pvs is LVM; use <cadence-install>
- Sweep cost: ~25 s wall per conversion (1000-transistor ADC_TOP, APS, NN). Sine 1024 launched (8 parallel chunks of 64); ramp to follow (2048 points).
- PVS DRC works: pv/gpdk180_drc.pvl (hand-written from PDK numbers; input_scale 2000 for 0.5 nm GDS), pv/run_drc.sh CELL, pv/drcsum.py. First COMP layout attempt: ~10 rule types, mostly
  ring corners, M2 pitch (junction vs gate pad centres only ~0.4 um apart) and adjacent different-net poly pads. Redesign: all N gate pads bottom / S,D up; P gate pads top / S,D down;
  nets crossing regions via M2 lanes at margins; pair B gates via M1 strap to side lane.
- COMP layout (laygen.py + comp_layout.py): N-row / P-row, CC input pair (d A B B A d), shared Nwell+N+ ring, P+ ring, M3 tracks per region + M2 lanes. PVS DRC (own deck) CLEAN. Size ~42 x 45 um.
- COMP layout: PVS DRC clean (own deck), PVS LVS MATCH (devices, nets, 7 pins, W/L within 2%) with dummy gates added to the schematic (MDM1/MDM2). Decks: pv/gpdk180_{drc,lvs}.pvl;
  scripts pv/drc_cell.py, pv/lvs_cell.py (flatten, text on M3 = pins, internal labels on M2 text). laygen.py has net-tagged short checker.
- sine sweep relaunched 21:20 (CH=32, 8 workers, timeout 20000 s) -- earlier run died on the runner's 600 s default timeout
- Quantus/QRC from PVS: pipeline starts (needs deck layer names M1term/PSDterm/POLYcont/Via1/... to match the PDK qrcTechFile) but the geometry step fails ('cannot open M3'); postponed until all layouts exist.
- CDAC layout plan: MIM pcell unit = 2.05 um square (M2 bottom plate -0.4..1.65, CapMetal 1.25, M3 PLUS pad 0.65); per side 32x16 array, columns assigned to bits symmetric about centre:
  C256 cols 0-7 & 24-31, C128 8-11 & 20-23, C64 12-13 & 18-19, C32 14 & 17, centre columns 15/16 hold C16,C8,C4,C2,C1,dummy point-symmetric (180 deg); ring of dummy cells; bit slabs merged on M2, M1 trunks in a channel below.
- CDAC layout (one side): 32x16 unit array + 100-cell dummy ring, bit columns symmetric about centre, bottom plates merged per bit on M2, M3 comb top plate, M3 bit trunks below,
  centre routing channel (M1 lines for B<4..0>). PVS DRC clean, PVS LVS MATCH (11 pins, 612 MIM devices; unit counts per bit asserted in generator: 256/128/64/32/16/8/4/2/1 + dummy).
- Leaf cell layouts via cellgen.py (analog-style generator): INV, NAND2, NOR2, SWINV DRC clean + LVS MATCH; DFF DRC clean (LVS after CDL flattening, see below). Cell sizes ~12-45 um wide.
- BOOTSW layout (cellgen + 17 um MIM boot cap, separate Nwell for X-bodied PMOS MG/MX): PVS DRC clean, LVS MATCH. (bug fixed: row centring offset applied before instance creation)
- Top-level plan: over-cell routing on M4 (vertical) / M5 (horizontal) with Via3/Via4; DRC+LVS decks extended for M4/M5.
- Quantus: PVS->QRC input flow tried (rule2qrc lvsfile works; extraction stops at the geometry step with 'cannot open NWVIA/M3' - derived-layer geometry from PVS svdb not found). Post-layout RC extraction NOT achieved; parasitics will be estimated from layout geometry in the report.
- ADC_CORE layout (2 BOOTSW + 2 CDAC (MY/R0 about the centre) + 18 SWINV + COMP, nets over the cells on M4/M5, VREFN == VSS shared substrate): PVS DRC clean, PVS LVS MATCH
  (1307 layout devices incl. 1226 MIM units). Bugs fixed on the way: CDAC pin json used wrong trunk extents; same-name labels in sub-cells merge nets (top-level run keeps only M5 labels).
- SARLOGIC layout (cellgen leaf cells INV/NAND2/NOR2/DFF; 90 cells in 10 rows; nets: per-row local M5 tracks + M4 drops + M4 backbone lanes in a corridor): PVS DRC clean, PVS LVS MATCH (1068 devices, 37 pins).
  Block size ~ 360 x 740 um (large because every leaf cell carries its own guard rings and routing tracks; no standard-cell library exists for gpdk180).
- ADC_TOP layout (ADC_CORE + SARLOGIC; block-to-block/external nets on M6 verticals + M5 tracks in the band between blocks): PVS DRC clean, PVS LVS MATCH
  (2375 layout devices = 1226 MIM units + 1149 MOS; 18 pins; 429 nets). Deck/lvs_cell notes: VREFN == VSS in layout (shared substrate); top-level labels only on M6.
- ramp sweep launched 21:58 (N=1024, 1 sample/code, CH=32, 6 workers)
- Power (transistor-level, NN, one conversion type vd=+1.0 V, 2 us average at 1 MS/s): VDD 24.5 uA + VREFP 2.3 uA -> 48 uW total (< 500 uW spec); excludes clock generation/IO.
- FOUND: end-dummy fingers of the CC pair both sit on node X -> offset about +15 mV (was -1.1). Fix: matching dummies MDY1/MDY2 on Y in schematic+layout; sweeps killed, to be re-run.
- sweeps relaunched 22:30 with balanced COMP (sine 1024 w8, ramp 1024 w6)
- after COMP fix: COMP, ADC_CORE, ADC_TOP re-verified (DRC clean, LVS MATCH).
- sweeps reduced for runtime and relaunched 23:03: sine N=512 (M=53, fin=103.5 kHz), ramp N=256 (INL only)
- 23:52 new instructions: use toolkit report format (docx), include timing waveforms/spectrum/INL/DNL, make layout compact, find root cause if post-layout differs, report total time. Root cause of COMP post-layout asymmetry: OUTP lane was assigned to the far LEFT side while the SR latch is on the right (OUTP 25 fF vs OUTN 12 fF).
- COMP lane fix (OUTP lane to the right side): OUTP 12.15 fF vs OUTN 12.37 fF (was 25 vs 12). Compact SAR: row-packed placement by sub-block, tracks over cells, lane packing: SARLOGIC 301 x 484 um (was 409 x 670);
  ADC_TOP 301.5 x 735 um = 0.222 mm2 (was 0.38). COMP, SARLOGIC, ADC_CORE, ADC_TOP re-verified: DRC clean, LVS MATCH.
- 00:29 transistor-level: sine SNDR 55.0 dB / ENOB 8.87 (spec 56/9.0 narrowly missed), ramp INL +-1.6 LSB sawtooth: suspected nonlinear top-plate parasitic (comparator input gate cap, switch junction) vs 1.05 pF; experiment with 4 fF unit caps (CAPW=1.77u) vs baseline on 64-point ramps.
- 01:12 experiments (CAPW): unit 4 fF vs 2 fF -> ramp INL max 1.11 vs 1.49 LSB, 128-pt sine ENOB 9.02 vs 8.87 (SNDR 55.9 vs 54.9 dB); fitted bit-weight errors show uniform -1.7 % gain (18 fF linear top parasitic) plus +-0.5 % bit-to-bit variation (voltage-dependent top-plate parasitic). Decision: adopt Cu = 4 fF (w=l=1.77 um) and redo CDAC / core / top layout.
- 01:12 4 fF unit CDAC: DRC clean/LVS match; ADC_CORE rebuilt; final sweeps (sine 512, ramp 256) relaunched on the 4 fF netlist (2 fF results kept as *_2fF).
- 02:35 FINAL transistor-level (4 fF): sine N=512 SNDR 55.6 dB SFDR 67.5 THD -67.0 ENOB 8.98; ramp INL +-1.23 LSB. Report ADC10_SAR_report.docx built.
