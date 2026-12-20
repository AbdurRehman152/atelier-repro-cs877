# E3 - PDK-gateway efficiency test (times, counts, pass/fail only)

Task text identical in both arms (see `scripts/e3_gateway_eval.py`), gpdk180, cells OTA5_A1..A3 / OTA5_B1..B3 in AI_TEST, fresh headless session per rep, model claude-opus-5-5.
Success = verified afterwards in Virtuoso: schematic exists with >=5 MOS devices, Check and Save 0 errors / 0 warnings, symbol exists, testbench cell exists, final answer reports gain and UGF.

| arm | rep | success | wall time (s) | tool calls | refused calls | tool errors | human interventions | tokens in | tokens out |
|---|---|---|---|---|---|---|---|---|---|
| A | 1 | y | 336.3 | 43 | 0 | 0 | 0 | 3145505 | 30143 |
| A | 2 | y | 292.0 | 37 | 0 | 0 | 0 | 2557818 | 30703 |
| A | 3 | y | 263.8 | 28 | 1 | 1 | 0 | 1516676 | 25947 |
| B | 1 | not run | - | - | - | - | - | - | - |
| B | 2 | not run | - | - | - | - | - | - | - |
| B | 3 | not run | - | - | - | - | - | - | - |

Arm A mean: wall 297 s, 36.0 tool calls, 28931 tokens out.

Notes
- Arm A (user arehman, direct virtuoso-bridge): 3/3 success, 0 human interventions. Rep 3 had 1 refused call and 1 tool error (the session recovered and finished).
- Arm B (user agent, vb-gateway only): NOT RUN. It needs a Claude Code session started as user `agent`; `sudo -n` to that user needs a password here, so it cannot be done from this session. No number is given for it.
- What the gateway can do (from its tool list, gateway.py): status, device_catalog, list_cells, schematic_build, set_params, cell_info, create_symbol, check_save, simulate. It cannot do layout, PVS DRC/LVS or Quantus; the task here only needs schematic, symbol, check, and AC simulation.
- Tokens are input (incl. cache reads) / output as reported by the CLI; they are dominated by cache reads over many tool turns.
