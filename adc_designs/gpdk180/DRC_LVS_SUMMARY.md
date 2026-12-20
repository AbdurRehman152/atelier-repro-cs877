# gpdk180 ADC_TOP: DRC / LVS summary (extracted from PVS result files)

Tool: PVS 23.10-p043. IMPORTANT: no vendor PVS/Pegasus deck for gpdk180 exists on this machine; the decks (pv/gpdk180_drc.pvl, pv/gpdk180_lvs.pvl) were hand-written by the agent from the widths/spaces/enclosures in the PDK rule files. They are NOT a foundry signoff deck (no density, antenna or latch-up rules).

## DRC (source: adc10/pv/run_ADC_TOP/DRC.rep, 2026-10-28 01:13:27)
- Rule checks executed: 44
- Rule checks with results (violations): 0

## LVS (source: adc10/pv/lvs_ADC_TOP/LVS.rep.cls, 2026-10-28 01:13:46)
- Run Result: MATCH; ERC results empty; 429 nets vs 429 nets; devices compared by type and W/L within 2 % (MIM values not compared; unit counts per bit asserted in the layout generator).
- Same-day block results: COMP, CDAC, BOOTSW, ADC_CORE, SARLOGIC each DRC clean / LVS MATCH (run_*/ and lvs_*/ folders).
- The design log reports 2375 layout devices for ADC_TOP (1226 MIM units + 1149 MOS).
