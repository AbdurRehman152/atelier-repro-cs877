# 10-bit SAR ADC — specification and phase plan

## 1. Target specification

| Parameter | Target |
| --- | --- |
| Architecture | Fully differential charge-redistribution SAR ADC |
| Technology | gpdk180 (Cadence generic 180 nm), 1.8 V devices |
| Resolution | 10 bits |
| Sampling rate | 1 MS/s |
| Supply | VDD = 1.8 V, VSS = 0 V |
| Reference | VREFP = 1.8 V, VREFN = 0 V (ideal sources in testbench) |
| Input range | Differential, ±1.8 V peak-to-peak differential, input common mode 0.9 V |
| Clock | External clock, 16 MHz (1 sample phase + 10 bit cycles + margin) |
| DNL / INL | |DNL| < 0.5 LSB, |INL| < 1 LSB |
| ENOB | ≥ 9.0 bits at fin ≈ 100 kHz (coherent sampling) |
| SNDR | ≥ 56 dB |
| Power | < 500 µW total at 1 MS/s |
| Outputs | D<9:0> (MSB = D<9>), EOC (end of conversion) |

## 2. Blocks

| Block (cell name) | Function | Key requirements |
| --- | --- | --- |
| `BOOTSW` | Bootstrapped sampling switch (one per side) | Ron variation small enough for 10-bit linearity at fin = 500 kHz; settle to < 0.5 LSB in the sample phase |
| `CDAC` | Binary-weighted capacitive DAC, one per side, top-plate sampling | Unit capacitor Cu from the PDK MIM capacitor; total ≥ 1 pF per side for kT/C noise; one dummy unit for the LSB; mismatch target for |DNL| < 0.5 LSB |
| `CDAC_SW` | Bottom-plate switches (to VREFP / VREFN) | Settle to < 0.5 LSB within one bit cycle |
| `COMP` | Dynamic comparator (StrongARM latch + SR latch) | Input-referred noise and offset < 0.5 LSB (≈ 1.7 mV); decision time < 20 ns for 1 LSB input |
| `SARLOGIC` | Synchronous SAR control + output register | Built from the PDK standard cells if gpdk180 has them, otherwise from transistor-level DFF/NAND/INV cells in `ADC10_SAR` |
| `ADC_TOP` | Top level: instantiates the blocks above through their symbols | Pins: VINP, VINN, CLK, RST, VREFP, VREFN, VDD, VSS, D<9:0>, EOC |

## 3. Verification plan

- Each block: its own testbench `TB_<block>` with the measurements in section 2.
- `TB_ADC_TOP`, transient:
  - **Ramp test**: slow differential ramp across the full range, ≥ 8 samples per code; compute DNL and INL from the code histogram.
  - **Sine test**: coherent sampling, 1024 or 2048 samples, fin ≈ 100 kHz; reconstruct output with an ideal 10-bit DAC (Verilog-A or post-processing), FFT to get SNDR, SFDR, ENOB.
  - **Power**: average supply current over the conversions.
- Post-processing in Python (numpy/matplotlib) from Spectre outputs; save plots.

## 4. Layout best practices (for the layout phases)

- **CDAC**: common-centroid placement of unit capacitors, a ring of dummy units around the array, identical routing to every unit, bottom plates routed to the switches, top plate as a shielded node, symmetric P and N arrays.
- **Comparator**: input pair interdigitated or common-centroid with dummies, fully symmetric layout and routing of differential nodes.
- **Switches**: sampling switches placed close to the CDAC top plates; matched P and N sides.
- **Guard rings**: substrate/well guard rings around the comparator and analog blocks; separate the digital SAR logic from the analog blocks.
- **Supplies**: separate analog (AVDD/AVSS) and digital (DVDD/DVSS) supply nets inside the top level, joined only at the pins; wide power rails; decoupling capacitors.
- **Routing**: differential signals routed as matched pairs; clocks and digital lines kept away from the CDAC top plates and comparator inputs, or shielded.
- **Checks**: every block PVS DRC clean and PVS LVS clean before integration; then Quantus extraction and post-layout simulation of the critical blocks and the top level.

## 5. Phase plan (do one phase per request, then stop)

| Phase | Work | Done when |
| --- | --- | --- |
| 0 | Explore: read the gpdk180 devices (nmos, pmos, MIM cap, any standard cells), the PVS DRC/LVS rule locations, and Spectre setup. Propose the unit capacitor and transistor sizing approach. Create the two libraries. | Report of what is available, no design yet |
| 1 | `COMP`: schematic, symbol, `TB_COMP` (offset, noise, delay) | Specs met in typical corner |
| 2 | `BOOTSW`: schematic, symbol, `TB_BOOTSW` (Ron vs input, settling, linearity) | Specs met |
| 3 | `CDAC` + `CDAC_SW`: schematics, symbols, `TB_CDAC` (settling, ideal-switch linearity) | Specs met |
| 4 | `SARLOGIC`: schematic, symbol, `TB_SARLOGIC` (correct bit sequence and timing) | Functional |
| 5 | `ADC_TOP`: integrate through symbols, `TB_ADC_TOP` ramp and sine tests | DNL/INL/ENOB/power reported against spec |
| 6 | Layout `COMP`, then `BOOTSW`, `CDAC_SW`, `SARLOGIC` (one block per request): DRC + LVS clean | 0 DRC and 0 LVS errors per block |
| 7 | Layout `CDAC` (common centroid with dummies): DRC + LVS clean | 0 errors |
| 8 | Top-level layout, DRC + LVS, Quantus extraction, post-layout `TB_ADC_TOP` | Post-layout results vs schematic results |
| 9 | Corners on the top level (only when asked) | Corner table |
