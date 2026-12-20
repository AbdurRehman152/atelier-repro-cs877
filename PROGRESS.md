# Overnight progress log (Atelier reproduction) — resumable notes

## Decisions (2026-11-24/25 night, user away; user said "take the decisions")
- PDK: gpdk180 (paper used SMIC 180 nm, 1.8 V). gpdk090 unusable (lib does not open, Assura-only decks).
- gpdk180 ships only Diva/Assura decks. Diva needs a usage terms we do not have; Assura not installed.
  -> Translated the vendor Diva DRC + extraction rules to PVS PVL myself (user informed before leaving; option A).
  Decks live OUTSIDE this repo: ~/Cadence_Work/ATELIER_REPRO_work/pv/ (gpdk180_drc.pvl, gpdk180_lvs.pvl, run scripts, validation/).
- LLM agents: Claude Opus 5.5 via headless `claude -p` (no tools, fresh context per call, no session persistence).
- Libraries: ATELIER_REPRO, ATELIER_REPRO_TB (bound to gpdk180), created 2026-11-24 23:37.

## Behavioral model history
- model v1 (discarded, archived in runs/_discarded_model_v1, logs/_discarded_model_v1): stage parasitic C only at stage output.
  Debug run found (a) PM read from Bode was meaningless for an open-loop-unstable feedforward design (PM=218 deg, follower unstable)
  -> fixed: PM = worst wrapped PM over all unity crossings + closed-loop (unity follower) pole check from MNA eigenvalues,
  cross-checked against Spectre `pz` (identical poles, scripts/validate_pz.py);
  (b) optimizer exploited missing gate capacitance of large/long feedforward stages (UGF 87 MHz with a 146 kHz closed-loop pole).
- model v2 (current): CIN(g,A) = g/(2*pi*fT(A)) at each stage's input node, COUT = 5 fF + 0.5*g/(2*pi*fT(A)) at output,
  fT(A) = min(5 GHz, 2e12/A^2). gm/Id = 15 for power. Conservative vs gpdk180 (NMOS fT ~5x higher at same A, PMOS similar).

## Campaign
- scripts/campaign.py, 2 workers, order S-1/A1, S-4/A1, S-1/A3, S-4/A3, S-2/A1, S-3/A1, S-5/A1, S-2/A3, S-3/A3, S-5/A3, 10 runs each.
- started 00:11 (model v2). results.csv appended per run. Re-running campaign.py skips runs that have state.json.

## PVS deck validation
- DRC: untouched gpdk180 pcells (nmos/pmos 2-finger L=1u, mimcap 10x10, polyres) -> only true latch-up flags (no taps).
  Negative test (10 injected violations + legal twins): 16/16 markers in violation zone, 0 in legal zone.
  Found & fixed: Diva enc(A B) = A encloses B (12D swapped); PVS default 1000 dbu/um vs gpdk180 2000 -> input_scale 2000.
- LVS: connectivity + nmos/pmos/mimcap/polyres extraction works; layout pcell params are floats (fw, fingers, l; no w).
- gm/Id tables: ~/Cadence_Work/ATELIER_REPRO_work/gmid (char_n/p.scs, gmid_tables.npy).

## Next
1. finish campaign -> summary.md, figures
2. transistor mapping of best S-4 (and S-1) opamp in gpdk180, schematic (nice65 engine), symbol, TB
3. comparator flow (StrongARM etc.), 10 runs, transistor-level, MC offset
4. floorplan -> layout -> DRC/LVS -> Quantus -> post-layout

## Status at usage-limit stop (2026-11-25 ~00:40)
- Campaign (scripts/campaign.py) still running in background: S-1/A1 10/10 success, S-4/A1 10/10 success; A3 runs in progress.
  NOTE: agent calls use `claude -p`; if the usage limit blocks them, runs fail and are logged as "RUN FAILED" in results.csv.
  Re-run `nohup .venv/bin/python -W ignore scripts/campaign.py > logs/campaign2.out &` later: it skips runs that have state.json
  (delete the FAILED rows from results.csv first).
- Comparator flow works (comparator/comparator_atelier.py, debug run COMP_run00). Best delay ~150 ps at 10 mV in 180 nm (spec 100 ps is 40-nm).
  Gotchas fixed: gpdk180 nmos1/pmos1 default as=ad=1u (m^2) -> must pass ad/as/pd/ps; gpdk180 mismatch not area-scaled -> Pelgrom sources.
- Transistor mapping: transistor/tx_opamp.py (gm/Id mapping) + tx_refine.py (<=100 sims). Test on S-4_A1_run04: all 7 specs met
  (122.7 dB, 1.85 MHz, PM 71, 24.1 uW, 262 uV, 473 nV/rtHz, 63 um^2, FoM 767).
- Schematic generator transistor/build_schematic.py: test cell ATELIER_REPRO/zz_sch_test, schCheck 0 errors 0 warnings.
## Remaining
1. after campaign: scripts/make_summary.py -> table + figures; write summary.md / README.md
2. pick best S-4 A3 run -> tx_refine -> build_schematic (final cell) -> symbol, TB in ATELIER_REPRO_TB, PDK-netlist check, corners, MC
3. comparator campaign (10 runs) + schematic
4. floorplan -> layout -> DRC (gpdk180_drc.pvl) / LVS (gpdk180_lvs.pvl) -> Quantus -> post-layout; screenshots; video

## 2026-11-25 04:20 resume
- usage-limit failures archived (runs/_failed_usage_limit, logs/_failed_usage_limit/failed_rows.csv); campaign restarted 04:22 (skips done runs).
- layout generator transistor/build_layout.py: test cell zz_lay_test -> DRC CLEAN (translated deck), LVS MATCH (6/6 pins) at 04:35.
  deck fixes: lvs_filter yes -mos (dummies), text_layer + port -text_layer for pins, explicit texttypes.
  sizing constraints from layout: unit W >= 1 um (rule 6C), input pair own unit W, even m, R1 <= 300k (triode units W=0.6).
- 04:45 OPAMP_S4 (from S-4_A3_run01 = NMCF+RC(v1,vout)+RC(v2,vout), same topology as paper Fig.6c):
  nominal-only refinement FoM 4873 but UNSTABLE at SF/FS corners -> corner-robust refinement (worst case of NN/SS/FF/SF/FS):
  NN 91.6 dB, 1.73 MHz, PM 91, 12.4 uW, sys offset 387 uV, 411 nV/rtHz, 22.2 um^2, FoM 1400; worst PM 76 (FS).
  Schematic/TB schCheck 0/0, PDK (si) netlist sims match, step settles 0.46 us, DRC CLEAN, LVS MATCH.
  PDK MC sigma 9 mV (gpdk180 mismatch = fixed 4 mV/device, not area-scaled).
- Virtuoso CIW is BLOCKED by a modal "Initialize Simulation Environment" form (from my simInitEnvWithArgs call at ~04:35).
  Left for the user (skill rule). All Virtuoso work now via batch `virtuoso -nograph` (transistor/vb.py).
- Quantus: gpdk180 2008 qrcTechFile not usable by Quantus 23.1 PVS flow (RCX script generator error) -> Techgen running on
  ICT written from the PDK procfile stack (pv/techgen/gpdk180.ict), started 04:32.

## 2026-11-25 09:20 resume
- Techgen finished 07:40 (pv/techgen/qrcTechFile from my gpdk180.ict) -> compiled with layer_setup/lvsfile (pv/qrctech2/typical) -> Quantus RC extraction WORKS.
- pex2scs.py converts Quantus HSPICE -> Spectre (nmos1/pmos1 + junction geometry; MIM caps (value 0 in extraction) set from drawn size).
- OPAMP_S4 v1 (robust, FoM 1400) FAILED post-layout: PM 91 -> 20 deg. Root cause found by elimination: 16 fF wiring cap on v2
  (C2 was only 90 fF). Archived as transistor/final/OPAMP_S4_v1_failed_postlayout.
- OPAMP_S4 v2 = parasitic-aware (node caps ~1.5x extracted) + 5-corner robust refinement (warm start):
  schematic NN 94.6 dB / 0.812 MHz / PM 87.2 / 8.46 uW / 240 uV / 316 nV / FoM 960; post-layout NN 94.6 / 0.811 / 85.7 / FoM 959,
  all corners pass post-layout (worst PM 77.4 FS). DRC CLEAN, LVS MATCH. Figures in transistor/final/OPAMP_S4/.
- Campaign restarted 09:21 (S-2/S-3/S-5 remaining). Comparator campaign after it.

## 2026-11-25 15:55 COMPLETE
- 100/100 opamp runs (A-1 44/50 success, A-3 49/50), 10/10 comparator runs (0/10 meet the 40-nm spec in 180 nm).
- summary.md (= summary_tables.md + summary_text.md), SLIDES_DATA.md, figures/, layout/ (screenshots, DRC/LVS images, floorplans,
  routing reports, 4 x 60 s videos: <cell>_build_video.mp4 and <cell>_build_video_with_timing.mp4).
- COMP_SA final = COMP_run02 with reset PMOS x3 (runs/COMP_run02_fix); first layout version archived (final/COMP_SA_v1_failed_postlayout).
- Copy cells VIDEO_OPAMP_S4, VIDEO_TB_OPAMP_S4, VIDEO_COMP_SA, VIDEO_TB_COMP_SA and zz_* test cells can be deleted.

## Deliverable 3 extras (19 Dec 2026)
- E1 llm_direct: 15/15 runs done, 15/15 success (results_baselines.csv). E2 cmaes_only: 15/15 done, 10/15 success. No failures.
- E3: arm A (direct bridge) 3/3 done, gateway_eval.csv/.md. Arm B NOT RUN (cannot become user agent; sudo needs a password).
- E4: ~/atelier_repro_release built by scripts/make_release.py and scrubbed (0 hits for <foundry>, <opt-path> <cadence-install> usage terms); git and gh are not installed, so no commit/tag/push.
- E5 not run. D3_RESULTS.md regenerated with scripts/make_d3_results.py (+ D3_NOTES.md).
