# Atelier reproduction (CS877 project)

Re-implementation of the design flow of *Atelier: An Automated Analog Circuit Design Framework via Multiple
LLM-Based Agents* (Shen et al., IEEE TCAD 2026). The authors' code, prompts and knowledge base are not public,
so the five agents (Selector, Analyzer, Sizer, Decider, Modifier) were rebuilt with Claude Opus 5.5 as the LLM,
a knowledge base written for this project, pycma CMA-ES with augmented-Lagrangian constraints (as in the paper),
and Cadence Spectre. Results and the comparison with the paper are in `summary.md`.

## Layout of this repository

| Path | Content |
|---|---|
| `kb/opamp_kb.json`, `kb/comparator_kb.json` | knowledge bases (topology selection, topology modification, netlist generation, design-specific ranges) |
| `scripts/behav.py` | behavioral netlist checks, batched Spectre AC simulation, metrics, closed-loop pole check, global 2-job Spectre limiter |
| `scripts/atelier.py` | the multi-agent flow for one opamp run (`--spec S-1 --mode 1 --run 3`) |
| `scripts/campaign.py` | all Table-IV runs (10 per spec/mode, 2 workers, skips finished runs) |
| `scripts/validate_pz.py` | cross-check of the Python MNA poles against Spectre `pz` |
| `scripts/baselines.py`, `scripts/baselines_campaign.py` | Deliverable 3: `llm_direct` baseline and `cmaes_only` ablation on the same benchmark (3 seeds x S-1..S-5) |
| `scripts/make_d3_results.py` | builds `D3_RESULTS.md` (per-method tables, cost table, gateway table, failures) from the CSVs |
| `scripts/e3_gateway_eval.py` | Deliverable 3: PDK-gateway efficiency test harness (arm A direct bridge / arm B vb-gateway) |
| `gateway/` | the vb-gateway code (`gateway.py`, `run.sh`), without its `config.json` |
| `scripts/make_summary.py`, `scripts/write_summary.py` | tables (`summary_table.csv`, `summary_tables.md`) and figures |
| `comparator/comp_eval.py`, `comparator/comparator_atelier.py` | transistor-level comparator testbench and agent flow (`--run N`) |
| `transistor/tx_opamp.py` | gm/Id mapping (behavioral -> unit transistors), Spectre testbench |
| `transistor/tx_refine.py` | <=100-sim transistor refinement (corner-robust, optional parasitic-aware) |
| `transistor/build_schematic.py`, `build_symbol.py`, `build_tb.py` | Virtuoso schematic / symbol / testbench generators (batch Virtuoso) |
| `transistor/build_layout.py` | layout generator (unit transistors, pools, guard rings, dummies, common centroid, balanced routing) |
| `transistor/final_flow.py` | schematic -> TB -> PDK netlist sims (corners, MC, step) -> layout -> DRC -> LVS (-> post-layout with `PEX=`) |
| `transistor/pex2scs.py` | Quantus HSPICE output -> Spectre subcircuit |
| `transistor/comp_tx.py` | comparator: unit quantization, schematic, symbol, layout |
| `transistor/render_*.py` | floorplan, layout and schematic images |
| `runs/` | per-run working data (`state.json` = full design history of a run) |
| `logs/` | one human-readable log per run (every agent prompt response, every simulation, decisions) |
| `results.csv`, `results_comparator.csv` | one row per run |
| `figures/`, `transistor/final/<cell>/` | figures and transistor-level results |

Not in this repository (PDK-derived, usage terms): the gpdk180 models, the translated PVS DRC/LVS decks and the Quantus
technology files. They live in `~/Cadence_Work/ATELIER_REPRO_work/pv/` on the lab VM (see section 4).

## 1. Environment

```bash
cd ~/atelier_repro
uv venv -p 3.15 .venv && VIRTUAL_ENV=.venv uv pip install cma numpy scipy matplotlib
# Cadence: spectre, virtuoso, si, strmout, pvs, qrc on PATH; claude CLI logged in
export GPDK180_MODELS=/path/to/gpdk180_v3.3/models/spectre/gpdk.scs   # transistor level only
```

## 2. Behavioral campaign (Table IV)

```bash
.venv/bin/python -W ignore scripts/atelier.py --spec S-4 --mode 3 --run 1        # one run
nohup .venv/bin/python -W ignore scripts/campaign.py > logs/campaign.out &        # all runs
.venv/bin/python scripts/make_summary.py && .venv/bin/python scripts/write_summary.py
```
`ATELIER_MODEL` selects the LLM (default `claude-opus-5-5`). At most two Spectre jobs run at once (file-lock semaphore in `behav.py`).

## 3. Comparator campaign (Table VII)

```bash
for i in $(seq 1 10); do .venv/bin/python -W ignore comparator/comparator_atelier.py --run $i; done
```

## 4. Transistor level, layout and post-layout (Tables V/VI)

```bash
cd transistor
ROBUST=1 PARA=1 START=runs/S-4_A3_run01_robust/refined.json ../.venv/bin/python tx_refine.py S-4_A3_run01 S-4
../.venv/bin/python final_flow.py runs/S-4_A3_run01_robust_para/refined.json OPAMP_S4 10      # sch, tb, sims, layout, DRC, LVS
PV=~/Cadence_Work/ATELIER_REPRO_work/pv
$PV/runqrc.sh OPAMP_S4 $PWD/final/OPAMP_S4/pv                                                    # Quantus RC extraction
../.venv/bin/python pex2scs.py final/OPAMP_S4/pv/OPAMP_S4.pex final/OPAMP_S4/pv/OPAMP_S4_pex.scs \
    runs/S-4_A3_run01_robust_para/layout_OPAMP_S4.json runs/S-4_A3_run01_robust_para/refined.json
PEX=$PWD/final/OPAMP_S4/pv/OPAMP_S4_pex.scs ../.venv/bin/python final_flow.py runs/S-4_A3_run01_robust_para/refined.json OPAMP_S4 10 sim
../.venv/bin/python comp_tx.py COMP_runNN COMPARATOR_SA                                          # comparator deliverables
```
Virtuoso libraries: `ATELIER_REPRO` (DUT schematics, symbols, layouts) and `ATELIER_REPRO_TB` (testbenches), both bound to gpdk180.
All Virtuoso edits run in batch Virtuoso (`virtuoso -nograph`, `transistor/vb.py`).

### Verification decks (lab VM only)
gpdk180 ships only Diva and Assura decks; Diva is not available on the VM and Assura is not installed on the VM. The vendor
`divaDRC.rul` / `divaEXT.rul` were translated rule by rule to PVS PVL (`gpdk180_drc.pvl`, `gpdk180_lvs.pvl`) and
validated: untouched gpdk180 pcells are clean, a cell with 10 injected violations produces 16/16 expected markers and
none on legal twins, generated layouts pass LVS. The gpdk180 2008 RC tech file cannot be read by Quantus 23.1, so a new
`qrcTechFile` was generated with Techgen from an ICT written from the PDK's own process stack (`pv/assura/rcx/procfile`)
and compiled with a layer map for the PVS LVS layers.

## Reproduce the report (Deliverable 3)

The report sources, the analysis script and the figure script are in `paper/` (see `paper/README.md`).

Run everything from the repository root with the venv of section 1 (`.venv/bin/python`). Each command rewrites the file named
after the arrow; the numbers in the report are copied from there.

| Report item | Command | Output |
|---|---|---|
| Table IV comparison (paper vs ours, all 10 cases) | `.venv/bin/python scripts/make_summary.py && .venv/bin/python scripts/write_summary.py` | `summary_tables.md` section 1, `summary_table.csv`, `figures/paper_vs_ours.png`, `figures/trajectory_best_run.png` |
| Baseline table (llm_direct, cmaes_only, Atelier-1/-3 per spec) | `.venv/bin/python -W ignore scripts/baselines_campaign.py && .venv/bin/python scripts/make_d3_results.py` | `results_baselines.csv`, `D3_RESULTS.md` section 1 |
| Cost table (runtime, simulations, LLM calls, tokens) | `.venv/bin/python scripts/make_d3_results.py` | `D3_RESULTS.md` section 2 |
| Gateway table | arm A (user with direct bridge): `python3 scripts/e3_gateway_eval.py run --arm A --rep N --out e3 && python3 scripts/e3_gateway_eval.py verify --arm A --rep N --out e3`; arm B (user `agent`, gateway tools only): see the docstring of `scripts/e3_gateway_eval.py`; then `.venv/bin/python scripts/make_d3_results.py` | `gateway_eval.csv`, `D3_RESULTS.md` section 3 |
| Failure table | `.venv/bin/python scripts/make_d3_results.py` (baseline failures, `logs/baselines_failures.csv`); campaign failures: `logs/_failed_usage_limit/failed_rows*.csv`; hand-written causes in `summary.md` section 5 | `D3_RESULTS.md` section 4, `summary.md` |
| Report figures 1-4, all report statistics (Fisher tests, failure table, gm/Id re-scoring, cost per run) | `python3 paper/analyze.py . && python3 paper/make_figs.py . paper/analysis.json paper/figs` | `paper/analysis.json`, `paper/figs/*.pdf` |
| Report PDF (Results and Discussion) | `cd paper && latexmk -pdf main_preview.tex` (IEEE Access template: `main_ieeeaccess.tex`, compile on Overleaf) | `paper/main_preview.pdf` |

`llm_direct` needs the `claude` CLI logged in (`ATELIER_MODEL` selects the model, default `claude-opus-5-5`); `cmaes_only` needs no LLM.
The two baselines are resumable: a run with `runs/<method>_<spec>_s<seed>/state.json` is skipped.

