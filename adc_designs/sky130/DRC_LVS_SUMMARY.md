# SKY130 ADC_TOP_V2: DRC / LVS summary (extracted from PVS result files)

Tool: PVS 23.10-p043. Layout = GDS from Virtuoso XStream Out (sky130_fd_pr_main.layermap), ADC10_SKY/ADC_TOP_V2/layout, GDS written 2026-10-30 16:52.

## DRC (source: adc_sky/pv/run_drc_ADC_TOP_V2/drc.sum, 2026-10-30 16:52:50)
- Rule deck: SKY130 PDK Sky130_DRC/sky130_rev_0.0_1.0.drc.pvl (run with PEGASUS_DRC pointing at the PDK Sky130_DRC folder; deck unmodified)
- Rule checks executed: 279
- Rule checks with results (violations): 0

## LVS (source: adc_sky/stockflow/lvs_ADC_TOP_V2_{stock,capdeck}/ADC_TOP_V2.rep.cls, 2026-10-30 16:52)
- Schematic = auCdl netlist of ADC10_SKY/ADC_TOP_V2/schematic (si, hierarchical, netlists/ADC_TOP_V2_hier.cdl in this pack)
- Stock PDK deck (Sky130_LVS/sky130.lvs.pvl, unmodified): **MISMATCH**. Run summary: '[ERROR] Parameter Mismatches; ERC empty; Extraction clean; Connectivity matches'. 17 parameter mismatches, all on capacitors (lvs_check_property C W/L).
- Project deck = copy of the PDK deck plus 'lvs_reduce_device C -parallel yes' (pv/sky130_adc.lvs.pvl): **MATCH** (ERC empty, extraction clean). Source CDL expands m-multiplied MIM instances to unit caps.
- LVS instance count quoted in design log / report: 1297 layout instances vs 1297 schematic instances (pv_summary.json).

## Per-cell regression with the stock deck vs the project deck (source: stockflow/all.log, 2026-10-30)
All 21 cells: DRC clean. Stock-deck LVS MATCH for every cell except CDAC (9 capacitor parameter mismatches), ADC_TOP and ADC_TOP_V2 (17 capacitor parameter mismatches). Project-deck LVS: MATCH for every cell.

Per-block table (pv_summary.json): see data/pv_summary.json
