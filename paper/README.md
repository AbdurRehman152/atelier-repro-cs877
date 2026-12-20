# paper/ : Deliverable 3 report sources

Run from the repository root. Requires Python 3 with numpy, scipy, matplotlib, and a LaTeX install.

| Output in the report | Command |
|---|---|
| All statistics (Table II p-values, Tables IV and VI, gm/Id re-scoring, A-3 backtracking) -> `paper/analysis.json` | `python3 paper/analyze.py .` |
| Fig. 1 (success, runtime), Fig. 2 (FoM spread), Fig. 3 (gm/Id), Fig. 4 (post-layout PM) | `python3 paper/make_figs.py . paper/analysis.json paper/figs` |
| Table V (transistor level) | values from `transistor/final/OPAMP_S4/results.json` |
| Table VII (comparator) | `results_comparator.csv` |
| Table III (baselines) | `results_baselines.csv` (E1, E2) |
| Table VIII (gateway) | `gateway_eval.csv` (E3) |
| Cost per run (Table IV, US$) | `LLM usage` block at the end of each file in `logs/` |
| Report PDF | `cd paper && latexmk -pdf main_preview.tex` (official template: `main_ieeeaccess.tex` on Overleaf) |
| Fig. 3 (op-amp schematic), Fig. 4 (SKY130 comparator) | circuitikz sources `paper/figs/opamp_ckt.tex`, `paper/figs/comp_ckt.tex`, drawn from `transistor/final/OPAMP_S4` and `adc_designs/sky130/netlists/COMP.cdl`; `cd paper/figs && pdflatex opamp_ckt.tex && pdflatex comp_ckt.tex` |
| Fig. 5 (SKY130 ADC layout) | `pip install gdstk && python3 paper/draw_layout.py adc_designs/sky130/ADC_TOP_V2.gds paper/figs/fig_sky_layout` |
| Fig. 6 (topology trajectory) | `python3 paper/draw_traj.py . paper/figs/fig_trajectory` |
| Table VII (SAR ADCs) | `adc_designs/sky130/data/{metrics,metrics_pl,power,mc_model,pv_summary}.json`, `adc_designs/gpdk180/data/{metrics,power_currents}.json`; every number and its source file is listed in `adc_designs/ADC_SUMMARY.md` |
