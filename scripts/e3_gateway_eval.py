#!/usr/bin/env python3
"""E3: PDK-gateway efficiency test. The SAME task is given to a fresh headless Claude Code session in two arms:
   arm A: user arehman, direct virtuoso-bridge (default tools, `virtuoso` skill)
   arm B: user agent, only the vb-gateway MCP tools (pass the agent's MCP flags after `--`)
Two steps, so that arm B can run under `agent` while the Virtuoso check runs under `arehman`:
   run    : start the session, record wall time, tool calls, refused calls, tool errors, tokens  -> <out>/e3_<arm><rep>.json
   verify : (as arehman) check the cells in Virtuoso (batch, schCheck 0/0, symbol, testbench) and append a row to
            gateway_eval.csv. Only counts, times and pass/fail are written; no values, device names or paths.
Standard library only, Python >= 3.6 (the system python of the lab VM).

Examples
  arm A (arehman):  e3_gateway_eval.py run --arm A --rep 1 --out ~/atelier_repro/e3 ; e3_gateway_eval.py verify --arm A --rep 1 --out ~/atelier_repro/e3
  arm B (agent)  :  e3_gateway_eval.py run --arm B --rep 1 --out /tmp/e3_B -- --mcp-config <agent's gateway mcp json> --strict-mcp-config
                    (then, as arehman)  e3_gateway_eval.py verify --arm B --rep 1 --out /tmp/e3_B --human-interventions N
"""
import argparse, csv, json, os, re, subprocess, sys, time

TASK = ("In library AI_TEST, build a 5-transistor OTA schematic (NMOS input pair, PMOS mirror load, NMOS tail) with pins "
        "VINP VINN VOUT VDD VSS IBIAS, run check_save to 0 errors / 0 warnings, create its symbol, build a testbench with a "
        "1 pF load, simulate AC at the typical corner and report DC gain and UGF. Use the gpdk180 process. "
        "Name the OTA cell {cell} and the testbench cell TB_{cell}. Do not touch any other cell.")
MODEL = os.environ.get("E3_MODEL", "claude-opus-5-5")
CSV = os.path.expanduser("~/atelier_repro/gateway_eval.csv")
FIELDS = ["arm", "rep", "cell", "success", "wall_s", "tool_calls", "refused_calls", "tool_errors", "human_interventions",
          "tokens_in", "tokens_out", "cost_usd", "checks", "note"]
BRIDGE = os.path.expanduser("~/virtuoso-bridge-lite/.venv/bin/virtuoso-bridge")


def run(a, extra):
    cell = "OTA5_%s%d" % (a.arm, a.rep)
    os.makedirs(a.out, exist_ok=True)
    work = os.path.join(a.out, "work_%s%d" % (a.arm, a.rep))
    os.makedirs(work, exist_ok=True)
    cmd = ["claude", "-p", "--model", MODEL, "--output-format", "stream-json", "--verbose", "--permission-mode", "auto",
           "--no-session-persistence"] + extra
    t0 = time.time()
    try:
        r = subprocess.run(cmd, input=TASK.format(cell=cell), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, cwd=work, timeout=a.timeout)
        out, timed_out = r.stdout, False
    except subprocess.TimeoutExpired as ex:
        out, timed_out = (ex.stdout.decode() if isinstance(ex.stdout, bytes) else (ex.stdout or "")), True
    wall = time.time() - t0
    open(os.path.join(a.out, "e3_%s%d.stream.jsonl" % (a.arm, a.rep)), "w").write(out)
    calls = errs = 0
    res = {}
    final_text = ""
    for ln in out.splitlines():
        try:
            j = json.loads(ln)
        except ValueError:
            continue
        if j.get("type") == "assistant":
            for b in j.get("message", {}).get("content", []):
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    calls += 1
        elif j.get("type") == "user":
            c = j.get("message", {}).get("content", [])
            for b in (c if isinstance(c, list) else []):
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
                    errs += 1
        elif j.get("type") == "result":
            res = j
    u = res.get("usage", {})
    final_text = res.get("result", "") or ""
    rec = dict(arm=a.arm, rep=a.rep, cell=cell, wall_s=round(wall, 1), tool_calls=calls,
               refused_calls=len(res.get("permission_denials", []) or []), tool_errors=errs,
               tokens_in=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
               tokens_out=u.get("output_tokens", 0), cost_usd=round(res.get("total_cost_usd", 0.0), 3),
               timed_out=timed_out, finished=bool(res), is_error=bool(res.get("is_error", False)),
               reported_gain=bool(re.search(r"(?i)gain[^\n]{0,80}\d", final_text)),
               reported_ugf=bool(re.search(r"(?i)(ugf|unity[- ]gain)[^\n]{0,80}\d", final_text)))
    json.dump(rec, open(os.path.join(a.out, "e3_%s%d.json" % (a.arm, a.rep)), "w"), indent=1)
    print(json.dumps(rec))


VERIFY_IL = '''let((cv chk n pm sym tb)
 cv = dbOpenCellViewByType("AI_TEST" "%(cell)s" "schematic" nil "r")
 printf("V_SCH %%L\\n" cv != nil)
 when(cv
   n = 0 pm = 0
   foreach(i cv~>instances n = n + 1 when(rexMatchp("mos" i~>cellName) pm = pm + 1))
   printf("V_NINST %%d\\nV_NMOS %%d\\n" n pm)
   chk = errset(schCheck(cv))
   printf("V_CHK %%L\\n" chk))
 printf("V_SYM %%L\\n" ddGetObj("AI_TEST" "%(cell)s" "symbol") != nil)
 tb = dbOpenCellViewByType("AI_TEST" "TB_%(cell)s" "schematic" nil "r")
 printf("V_TB %%L\\n" tb != nil)
 when(tb printf("V_TBINST %%d\\n" length(tb~>instances))))
exit()
'''


def verify(a):
    rec = json.load(open(os.path.join(a.out, "e3_%s%d.json" % (a.arm, a.rep))))
    cell = rec["cell"]
    il = os.path.join(a.out, "verify_%s.il" % cell)
    open(il, "w").write(VERIFY_IL % dict(cell=cell))
    log = il + ".log"
    subprocess.run(["virtuoso", "-nograph", "-replay", il, "-log", log], cwd=os.path.expanduser("~/Cadence_Work"),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    txt = open(log, errors="ignore").read() if os.path.exists(log) else ""
    g = lambda k: (re.findall(r"\\o %s (.*)" % k, txt) or [""])[-1].strip()
    sch, sym, tb = g("V_SCH") == "t", g("V_SYM") == "t", g("V_TB") == "t"
    nmos = int(g("V_NMOS") or 0)
    m = re.search(r"\((\d+) (\d+)\)", g("V_CHK"))
    chk_ok = bool(m) and m.group(1) == "0" and m.group(2) == "0"
    ok = sch and nmos >= 5 and chk_ok and sym and tb and rec["reported_gain"] and rec["reported_ugf"] and rec["finished"] and not rec["timed_out"]
    checks = "schematic=%s mos>=5=%s check_0_0=%s symbol=%s testbench=%s reported_gain_ugf=%s" % (
        "Y" if sch else "N", "Y" if nmos >= 5 else "N", "Y" if chk_ok else "N", "Y" if sym else "N", "Y" if tb else "N",
        "Y" if (rec["reported_gain"] and rec["reported_ugf"]) else "N")
    note = a.note or ("direct virtuoso-bridge: layout, PVS DRC/LVS and Quantus also reachable (not part of this task)" if a.arm == "A" else
                      "gateway tools only (status, device_catalog, list_cells, schematic_build, set_params, cell_info, create_symbol, "
                      "check_save, simulate): no layout/PVS/Quantus in this gateway version")
    if rec["timed_out"]:
        note = "TIMED OUT; " + note
    row = dict(arm=rec["arm"], rep=rec["rep"], cell=cell, success="y" if ok else "n", wall_s=rec["wall_s"], tool_calls=rec["tool_calls"],
               refused_calls=rec["refused_calls"], tool_errors=rec["tool_errors"], human_interventions=a.human_interventions,
               tokens_in=rec["tokens_in"], tokens_out=rec["tokens_out"], cost_usd=rec["cost_usd"], checks=checks, note=note)
    new = not os.path.exists(CSV)
    with open(CSV, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    # leave the live Virtuoso usable: dismiss any modal dialog a session may have left behind
    if a.arm == "A" and os.path.exists(BRIDGE):
        subprocess.run([BRIDGE, "dismiss-dialog"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    print(json.dumps(row))


if __name__ == "__main__":
    argv = sys.argv[1:]
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["run", "verify"])
    ap.add_argument("--arm", required=True, choices=["A", "B"])
    ap.add_argument("--rep", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=2400)
    ap.add_argument("--human-interventions", type=int, default=0)
    ap.add_argument("--note", default="")
    a = ap.parse_args(argv)
    run(a, extra) if a.step == "run" else verify(a)
