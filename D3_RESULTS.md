# Deliverable 3: baselines and ablation on the same behavioral benchmark

All numbers are computed by `scripts/make_d3_results.py` from `results.csv`, `results_baselines.csv`, `gateway_eval.csv` and the failure logs. Same spec sets (Table III), same behavioral model (`scripts/behav.py`), same success rule (Gain, GBW, PM, Power met and closed-loop follower stable), same FoM = GBW[MHz]*CL[pF]/Power[mW]. LLM: `claude-opus-5-5` through `claude -p` for every LLM method. llm_direct and cmaes_only: 3 seeds per spec (seeds 1-3; for llm_direct the seed only labels the run because the LLM cannot be seeded). Atelier-1/-3: the 10 independent runs per spec of the main campaign (random CMA-ES seeds).

FoM is the mean +/- sd over the *successful* runs only (as in the paper's Table IV); runtime is the mean +/- sd over all runs of the cell; `sims` = simulations per run; tokens are per run (input incl. cache / output).

## 1. Per method and spec

| Spec | Method | Success | FoM mean +/- sd (successful runs) | Runtime (min) | Sims / run | LLM calls / run | Tokens in / out per run |
|---|---|---|---|---|---|---|---|
| S-1 | LLM-direct sizing (<=20 sims) | 3/3 | 278 +/- 18 | 0.52 +/- 0.01 | 1 +/- 0 | 3.0 | 8400 / 3173 |
| S-1 | CMA-ES only, NMCF (200 sims, no LLM) | 3/3 | 395 +/- 21 | 0.06 +/- 0.00 | 200 +/- 0 | 0.0 | 0 / 0 |
| S-1 | Atelier-1 (agents + CMA-ES, 200 sims max) | 10/10 | 2166 +/- 1321 | 1.54 +/- 0.11 | 200 +/- 0 | 8.5 | 16227 / 8185 |
| S-1 | Atelier-3 (agents + CMA-ES, 400 sims max) | 10/10 | 2680 +/- 2550 | 2.97 +/- 0.22 | 400 +/- 0 | 16.6 | 33075 / 16042 |
| S-2 | LLM-direct sizing (<=20 sims) | 3/3 | 203 +/- 62 | 0.56 +/- 0.01 | 1 +/- 0 | 3.0 | 8400 / 3405 |
| S-2 | CMA-ES only, NMCF (200 sims, no LLM) | 2/3 | 85 +/- 15 | 0.06 +/- 0.00 | 200 +/- 0 | 0.0 | 0 / 0 |
| S-2 | Atelier-1 (agents + CMA-ES, 200 sims max) | 10/10 | 326 +/- 260 | 1.56 +/- 0.12 | 200 +/- 0 | 8.1 | 15076 / 8422 |
| S-2 | Atelier-3 (agents + CMA-ES, 400 sims max) | 10/10 | 1488 +/- 637 | 3.29 +/- 0.19 | 400 +/- 0 | 16.6 | 32854 / 16176 |
| S-3 | LLM-direct sizing (<=20 sims) | 3/3 | 332 +/- 34 | 0.94 +/- 0.50 | 1 +/- 0 | 3.3 | 9578 / 5809 |
| S-3 | CMA-ES only, NMCF (200 sims, no LLM) | 1/3 | 474 | 0.06 +/- 0.00 | 200 +/- 0 | 0.0 | 0 / 0 |
| S-3 | Atelier-1 (agents + CMA-ES, 200 sims max) | 8/10 | 1125 +/- 666 | 1.60 +/- 0.10 | 200 +/- 0 | 8.2 | 15373 / 8401 |
| S-3 | Atelier-3 (agents + CMA-ES, 400 sims max) | 10/10 | 2800 +/- 1568 | 3.36 +/- 0.30 | 400 +/- 0 | 16.2 | 31633 / 17155 |
| S-4 | LLM-direct sizing (<=20 sims) | 3/3 | 238 +/- 34 | 0.62 +/- 0.06 | 1 +/- 0 | 3.3 | 9464 / 3791 |
| S-4 | CMA-ES only, NMCF (200 sims, no LLM) | 2/3 | 575 +/- 247 | 0.06 +/- 0.00 | 200 +/- 0 | 0.0 | 0 / 0 |
| S-4 | Atelier-1 (agents + CMA-ES, 200 sims max) | 10/10 | 1393 +/- 1356 | 1.50 +/- 0.09 | 200 +/- 0 | 8.0 | 14777 / 7962 |
| S-4 | Atelier-3 (agents + CMA-ES, 400 sims max) | 10/10 | 4093 +/- 3168 | 3.04 +/- 0.20 | 400 +/- 0 | 16.7 | 33517 / 16442 |
| S-5 | LLM-direct sizing (<=20 sims) | 3/3 | 5324 +/- 1433 | 2.59 +/- 0.48 | 2 +/- 0 | 4.0 | 11880 / 16017 |
| S-5 | CMA-ES only, NMCF (200 sims, no LLM) | 2/3 | 12096 +/- 5001 | 0.06 +/- 0.00 | 200 +/- 0 | 0.0 | 0 / 0 |
| S-5 | Atelier-1 (agents + CMA-ES, 200 sims max) | 6/10 | 13729 +/- 10369 | 1.71 +/- 0.10 | 200 +/- 0 | 8.2 | 15500 / 9523 |
| S-5 | Atelier-3 (agents + CMA-ES, 400 sims max) | 9/10 | 50765 +/- 31403 | 3.88 +/- 0.41 | 400 +/- 0 | 16.6 | 33571 / 17203 |

## 2. Cost summary (all specs pooled)

| Method | Runs | Success | Avg runtime (min) | Avg sims | Avg LLM calls | Avg tokens in / out | Tokens (in+out) per successful run |
|---|---|---|---|---|---|---|---|
| LLM-direct sizing (<=20 sims) | 15 | 15/15 | 1.05 +/- 0.85 | 1 +/- 0 | 3.3 | 9544 / 6439 | 15983 |
| CMA-ES only, NMCF (200 sims, no LLM) | 15 | 10/15 | 0.06 +/- 0.00 | 200 +/- 0 | 0.0 | 0 / 0 | 0 |
| Atelier-1 (agents + CMA-ES, 200 sims max) | 50 | 44/50 | 1.58 +/- 0.13 | 200 +/- 0 | 8.2 | 15391 / 8498 | 27147 |
| Atelier-3 (agents + CMA-ES, 400 sims max) | 50 | 49/50 | 3.31 +/- 0.43 | 400 +/- 0 | 16.5 | 32930 / 16603 | 50544 |

Note on llm_direct: the protocol stops as soon as every constraint is met, so its FoM is the FoM of the *first feasible design*, not an optimized one; the optimizer-based methods keep maximizing FoM until their budget ends. Success rate and cost are directly comparable, FoM is not.

## 3. PDK gateway efficiency test (E3)

| arm | rep | cell | success | wall_s | tool_calls | refused_calls | tool_errors | human_interventions | tokens_in | tokens_out | cost_usd | checks | note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 1 | OTA5_A1 | y | 336.3 | 43 | 0 | 0 | 0 | 3145505 | 30143 | 2.048 | schematic=Y mos>=5=Y check_0_0=Y symbol=Y testbench=Y reported_gain_ugf=Y | direct virtuoso-bridge: layout, PVS DRC/LVS and Quantus also reachable (not part of this task) |
| A | 2 | OTA5_A2 | y | 292.0 | 37 | 0 | 0 | 0 | 2557818 | 30703 | 1.792 | schematic=Y mos>=5=Y check_0_0=Y symbol=Y testbench=Y reported_gain_ugf=Y | direct virtuoso-bridge: layout, PVS DRC/LVS and Quantus also reachable (not part of this task) |
| A | 3 | OTA5_A3 | y | 263.8 | 28 | 1 | 1 | 0 | 1516676 | 25947 | 1.303 | schematic=Y mos>=5=Y check_0_0=Y symbol=Y testbench=Y reported_gain_ugf=Y | direct virtuoso-bridge: layout, PVS DRC/LVS and Quantus also reachable (not part of this task) |
| B | 1 | OTA5_B1 | not run |  |  |  |  |  |  |  |  |  | NOT RUN: needs a Claude Code session as user agent; sudo to agent needs a password in this session. Harness ready: scripts/e3_gateway_eval.py |
| B | 2 | OTA5_B2 | not run |  |  |  |  |  |  |  |  |  | NOT RUN: needs a Claude Code session as user agent; sudo to agent needs a password in this session. Harness ready: scripts/e3_gateway_eval.py |
| B | 3 | OTA5_B3 | not run |  |  |  |  |  |  |  |  |  | NOT RUN: needs a Claude Code session as user agent; sudo to agent needs a password in this session. Harness ready: scripts/e3_gateway_eval.py |

## 4. Things that failed or could not be done

- No baseline run failed (no row in `logs/baselines_failures.csv`).

## 5. Notes and caveats

- **llm_direct early stop.** The protocol stops at the first design that meets every spec, so its success rate is high (15/15) and its FoM is the first feasible design's FoM, not an optimized one. Success and cost are comparable across methods; FoM is not. A 20-iteration "keep maximizing FoM" variant was not run.
- **cmaes_only** (fixed NMCF, no agents, 200 sims): 10/15 success; it is far cheaper (no tokens, about 4 s per run).
- **E3 arm B (gateway) was not run**: it needs a Claude Code session as user `agent`, and this session cannot switch to that user (sudo needs a password). Arm A (direct bridge) was run 3/3. See `gateway_eval.md`.
- **E4**: `git` and `gh` are not installed on the lab VM, so the release folder `~/atelier_repro_release` is built and scrubbed but not a git repository, not committed, not tagged and not pushed.
- **E5** (LLM-seeded BO) was not run.

