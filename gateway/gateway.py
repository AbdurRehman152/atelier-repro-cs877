#!/usr/bin/env python3
"""vb-gateway: a PDK-safe MCP server between Claude Code and virtuoso-bridge.

Runs as the PDK owner (arehman), started by the restricted user (agent) through
one fixed sudo rule. Claude never gets raw SKILL, file access or raw logs:
only the fixed tools below, with every reply filtered before it leaves.

Transport: MCP over stdio (JSON-RPC 2.0, one message per line).
"""
from __future__ import annotations

import json
import re
import sys
import time
import traceback
import uuid
from pathlib import Path

# Keep stdout for MCP replies only; anything a library prints goes to stderr
# (which run.sh sends to a private log file, never to Claude).
_OUT = sys.stdout
sys.stdout = sys.stderr

CONF_PATH = Path("config.json")
STATE = Path.home() / ".vb-gateway"
RUNS = STATE / "runs"
AUDIT = STATE / "audit.log"
MAX_TEXT = 8000
MAX_JSON = 120000

NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
INST_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_<>:\[\]]{0,63}$")
VALUE_RE = re.compile(r"^(?:[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?[a-zA-Z]{0,4}|[A-Za-z_][A-Za-z0-9_]{0,40})$")
ORIENTS = {"R0", "R90", "R180", "R270", "MX", "MY", "MXR90", "MYR90"}
DIRECTIONS = {"input", "output", "inputOutput"}
MODEL_PARAMS = re.compile(
    r"\b(vth0|toxe|toxp|dvt0|dvt1|ndep|nsd|lpe0|voff|k1|k2|u0|ua|ub|uc|vsat|"
    r"nfactor|cdsc|eta0|pclm|rdsw|cgso|cgdo|cj|cjsw|mjsw|pbsw|ags|a0|keta|"
    r"pdiblc1|pdiblc2|drout|pvag|delta|kt1|ute|xj|lint|wint)\s*=", re.I)


# ----------------------------------------------------------------- config
def _load_conf() -> dict:
    conf = json.loads(CONF_PATH.read_text())
    conf.setdefault("generic_libs", ["analogLib", "basic"])
    conf.setdefault("fingerprints", [])
    return conf


CONF = _load_conf()


def _audit(kind: str, data) -> None:
    try:
        STATE.mkdir(mode=0o700, exist_ok=True)
        with AUDIT.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"),
                                "kind": kind, "data": data}, default=str) + "\n")
    except Exception:
        pass


# -------------------------------------------------------------- redaction
def _real_to_alias() -> list[tuple[str, str]]:
    pairs = []
    for alias, d in CONF.get("devices", {}).items():
        for key in ("cell", "model"):
            if d.get(key):
                pairs.append((d[key], alias))
    for proc in CONF.get("models", {}).values():
        for alias, section in proc.get("corners", {}).items():
            if section and section != alias:
                pairs.append((section, alias))
    # longest first so e.g. nch_lvt_mac is replaced before nch
    return sorted(pairs, key=lambda p: -len(p[0]))


def redact(text) -> str:
    """Filter everything that goes back to Claude."""
    s = str(text)
    for root in CONF.get("pdk_roots", []):
        s = s.replace(root, "<PDK>")
    for real, alias in _real_to_alias():
        s = re.sub(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(real), alias, s)
    for lib in CONF.get("pdk_libs", []):
        s = re.sub(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(lib), "<pdklib>", s)
    out = []
    for line in s.splitlines():
        if "<PDK>" in line:
            line = "[line removed: referred to a PDK file]"
        elif MODEL_PARAMS.search(line):
            line = "[line removed: looked like model parameters]"
        elif len(re.findall(r"\b\w+\s*=\s*[-+]?[\d.]", line)) >= 4:
            line = "[line removed: many parameter assignments]"
        elif any(fp and fp in line for fp in CONF["fingerprints"]):
            line = "[line removed: matched a PDK fingerprint]"
        out.append(line)
    return "\n".join(out)


# ------------------------------------------------------------ bridge access
_CLIENT = None


def _client():
    global _CLIENT
    if _CLIENT is None:
        from virtuoso_bridge import VirtuosoClient
        _CLIENT = VirtuosoClient.from_env()
    return _CLIENT


def _skill(expr: str, timeout: int = 60) -> str:
    r = _client().execute_skill(expr, timeout=timeout)
    if not getattr(r, "ok", False):
        raise RuntimeError("; ".join(getattr(r, "errors", []) or ["SKILL call failed"]))
    from virtuoso_bridge import decode_skill_output
    return decode_skill_output(r.output)


def _q(s: str) -> str:
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')


# -------------------------------------------------------------- validation
def _need(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _writable(lib: str) -> None:
    _need(lib in CONF["writable_libs"],
          "library %r is not writable; allowed: %s" % (lib, CONF["writable_libs"]))


def _readable(lib: str) -> None:
    _need(lib in CONF["writable_libs"] or lib in CONF.get("design_libs", []),
          "library %r is not in the allowed design libraries" % lib)


def _cell(cell: str) -> None:
    _need(bool(NAME_RE.match(cell or "")), "bad cell name %r" % cell)


def _master(m: str) -> tuple[str, str, str]:
    """Device alias -> real (lib, cell, view); or LIB/CELL for design/generic libs."""
    devs = CONF.get("devices", {})
    if m in devs:
        d = devs[m]
        return d["lib"], d["cell"], d.get("view", "symbol")
    _need("/" in m, "unknown device %r; use device_catalog, or LIB/CELL" % m)
    lib, cell = m.split("/", 1)
    _need(lib in CONF["generic_libs"] or lib in CONF["writable_libs"]
          or lib in CONF.get("design_libs", []),
          "library %r not allowed for instances" % lib)
    _cell(cell)
    return lib, cell, "symbol"


# --------------------------------------------------------------- tools
def t_status(a: dict) -> str:
    out = _skill("1+1", timeout=15).strip()
    return "bridge OK" if out == "2" else "bridge answered unexpectedly"


def t_device_catalog(a: dict) -> str:
    return json.dumps({
        "devices": {k: v.get("desc", "") for k, v in CONF.get("devices", {}).items()},
        "generic_libs": CONF["generic_libs"],
        "writable_libs": CONF["writable_libs"],
        "design_libs": CONF.get("design_libs", []),
        "processes": {k: sorted(v.get("corners", {})) for k, v in CONF.get("models", {}).items()},
        "param_allowlist": CONF["param_allowlist"],
        "note": "Place devices by alias, e.g. master='nmos'. Generic parts: 'analogLib/vdc'.",
    }, indent=1)


def t_list_cells(a: dict) -> str:
    lib = a["lib"]
    _readable(lib)
    out = _skill("let((l) l = ddGetObj(%s) if(l sort(l~>cells~>name 'alphalessp) nil))" % _q(lib))
    return redact("cells in %s: %s" % (lib, out.strip()))


def t_schematic_build(a: dict) -> str:
    lib, cell = a["lib"], a["cell"]
    _writable(lib)
    _cell(cell)
    fresh, replace = bool(a.get("fresh")), bool(a.get("replace"))
    ops = a.get("ops") or []
    _need(isinstance(ops, list) and len(ops) <= 400, "ops must be a list (max 400)")
    from virtuoso_bridge.virtuoso.schematic.ops import (
        schematic_create_inst_by_master_name as op_inst,
        schematic_create_pin_at_instance_term as op_pin,
        schematic_create_wire_between_instance_terms as op_wire,
        schematic_label_instance_term as op_label,
    )
    # validate everything before touching Virtuoso
    plan = []
    for op in ops:
        k = (op.get("op") or "").lower()
        if k == "inst":
            ml, mc, mv = _master(op["master"])
            _need(bool(INST_RE.match(op["name"])), "bad instance name")
            orient = op.get("orient", "R0") or "R0"
            _need(orient in ORIENTS, "bad orient")
            plan.append((k, (ml, mc, mv, op["name"], float(op["x"]), float(op["y"]), orient), {}))
        elif k == "wire":
            for f in ("from_inst", "to_inst", "from_term", "to_term"):
                _need(bool(INST_RE.match(op[f])), "bad name in %s" % f)
            plan.append((k, (op["from_inst"], op["from_term"], op["to_inst"], op["to_term"]), {}))
        elif k == "pin":
            d = op.get("direction", "inputOutput") or "inputOutput"
            _need(d in DIRECTIONS, "bad direction")
            for f in ("at_inst", "at_term", "name"):
                _need(bool(INST_RE.match(op[f])), "bad name in %s" % f)
            plan.append((k, (op["at_inst"], op["at_term"], op["name"]), {"direction": d}))
        elif k == "label":
            for f in ("inst", "term", "net"):
                _need(bool(INST_RE.match(op[f])), "bad name in %s" % f)
            plan.append((k, (op["inst"], op["term"], op["net"]), {}))
        else:
            raise ValueError("bad op %r (inst/wire/pin/label)" % op.get("op"))
    fn = {"inst": op_inst, "wire": op_wire, "pin": op_pin, "label": op_label}
    c = _client()
    ed = c.schematic.create(lib, cell) if fresh else c.schematic.modify(lib, cell)
    if fresh and not replace:
        ed.add('when(ddGetObj(%s %s "schematic") error("cell exists; pass replace=true"))'
               % (_q(lib), _q(cell)))
    done = {"inst": 0, "wire": 0, "pin": 0, "label": 0}
    with ed:
        for k, args, kw in plan:
            ed.add(fn[k](*args, **kw))
            done[k] += 1
    return "built %s/%s: %s" % (lib, cell, done)


def t_set_params(a: dict) -> str:
    lib, cell, inst = a["lib"], a["cell"], a["inst"]
    _writable(lib)
    _cell(cell)
    _need(bool(INST_RE.match(inst)), "bad instance name")
    params = a.get("params") or {}
    _need(isinstance(params, dict) and params, "params must be a non-empty object")
    for k, v in params.items():
        _need(k in CONF["param_allowlist"], "parameter %r not allowed" % k)
        _need(bool(VALUE_RE.match(str(v))), "bad value for %s: %r" % (k, v))
    from virtuoso_bridge.virtuoso.schematic.params import _run_batched_param_update
    applied = _run_batched_param_update(_client(), lib, cell, inst,
                                        {k: str(v) for k, v in params.items()})
    return "set on %s: %s (callbacks run, check+save done)" % (inst, sorted(applied))


def t_check_save(a: dict) -> str:
    lib, cell = a["lib"], a["cell"]
    _writable(lib)
    _cell(cell)
    rep = _client().schematic.check_and_save(lib, cell)
    lines = ["status=%s errors=%s warnings=%s saved=%s" % (
        rep.status, rep.check_error_count, rep.check_warning_count, rep.saved)]
    for d in (rep.diagnostics or [])[:30]:
        lines.append("%s %s %s" % (d.severity, d.code, str(d.message)[:300]))
    return redact("\n".join(lines))


def t_cell_info(a: dict) -> str:
    lib, cell = a["lib"], a["cell"]
    _readable(lib)
    _cell(cell)
    out = _skill(
        "let((c cv views pins) c = ddGetObj(%s %s) "
        "unless(c error(\"cell not found\")) "
        "views = c~>views~>name "
        "cv = when(member(\"schematic\" views) dbOpenCellViewByType(%s %s \"schematic\" \"\" \"r\")) "
        "pins = when(cv mapcar(lambda((term) list(term~>name term~>direction)) cv~>terminals)) "
        "when(cv dbClose(cv)) list(views pins))" % (_q(lib), _q(cell), _q(lib), _q(cell)))
    return redact("%s/%s  (views pins): %s" % (lib, cell, out.strip()))


def t_create_symbol(a: dict) -> str:
    lib, cell = a["lib"], a["cell"]
    _writable(lib)
    _cell(cell)
    replace = bool(a.get("replace"))
    out = _skill(
        "let((c) c = ddGetObj(%s %s) "
        "unless(c && member(\"schematic\" c~>views~>name) error(\"no schematic view\")) "
        "when(member(\"symbol\" c~>views~>name) && !%s error(\"symbol exists; pass replace=true\")) "
        "if(schViewToView(%s %s %s %s \"schematic\" \"symbol\" "
        "\"schSchemToPinList\" \"schPinListToSymbol\") \"symbol created\" \"symbol creation failed\"))"
        % (_q(lib), _q(cell), "t" if replace else "nil", _q(lib), _q(cell), _q(lib), _q(cell)),
        timeout=120)
    return redact("%s/%s: %s" % (lib, cell, out.strip().strip('"')))


ANALYSIS_LINE = re.compile(
    r"""^\s*(?:
        //.* |
        save\s+[A-Za-z0-9_:<>\[\]. \t]+ |
        (?:ic|nodeset)\s+[A-Za-z0-9_:<>\[\]=.+\- \t]+ |
        parameters\s+[A-Za-z0-9_=.+\-*/() \t]+ |
        [A-Za-z_]\w*\s+(?:tran|dc|ac|noise|xf|stb|sp|pss|pac|pnoise|options)\b[A-Za-z0-9_=.+\-*/()\[\]: \t]*
    )\s*$""", re.X)
FORBIDDEN = re.compile(r"\b(include|ahdl_include|shell|info|rawfile|write|writefinal|"
                       r"system|simulator|library|section)\b|[\"'`$]", re.I)


def _check_analyses(text: str) -> list[str]:
    text = re.sub(r"\\\s*\n", " ", text or "")
    lines = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        body = ln.split("//", 1)[0]
        _need(not FORBIDDEN.search(body), "forbidden keyword or quote in: %s" % ln.strip()[:120])
        _need(bool(ANALYSIS_LINE.match(ln)), "statement not allowed: %s" % ln.strip()[:120])
        lines.append(ln)
    _need(len(lines) <= 60, "too many analysis lines")
    return lines


def _clean_netlist(inp: Path) -> list[str]:
    pkg = inp.parent.resolve()
    keep = []
    for ln in inp.read_text(errors="replace").splitlines():
        st = ln.strip()
        if re.match(r"^(include|ahdl_include|\.include|\.inc|\.lib)\b", st, re.I):
            m = re.search(r'"([^"]+)"', st)
            target = (pkg / m.group(1)).resolve() if m else None
            if target and (target == pkg or pkg in target.parents) and target.exists():
                keep.append(ln)  # support file inside the exported package
            elif target and m and st.lower().startswith("ahdl_include") and \
                    not any(str(target).startswith(r) for r in CONF.get("pdk_roots", [])):
                keep.append(ln)  # user's own Verilog-A
            continue  # model includes are dropped; the gateway adds its own
        keep.append(ln)
    return keep


def _resample(vec: list, n: int) -> list:
    if len(vec) <= n:
        idx = range(len(vec))
    else:
        idx = sorted({round(i * (len(vec) - 1) / (n - 1)) for i in range(n)})
    out = []
    for i in idx:
        v = vec[i]
        if isinstance(v, complex):
            out.append([float("%.6g" % v.real), float("%.6g" % v.imag)])
        elif isinstance(v, (int, float)):
            out.append(float("%.6g" % v))
        else:
            out.append(str(v))
    return out


def t_simulate(a: dict) -> str:
    lib, cell = a["lib"], a["cell"]
    _readable(lib)
    _cell(cell)
    proc = a.get("process") or CONF.get("default_process")
    _need(proc in CONF.get("models", {}), "unknown process %r" % proc)
    corners = CONF["models"][proc]["corners"]
    corner = a.get("corner") or "tt"
    _need(corner in corners, "unknown corner %r; have %s" % (corner, sorted(corners)))
    analyses = _check_analyses(a.get("analyses", ""))
    _need(any(re.search(r"\b(tran|dc|ac|noise|xf|stb|sp|pss)\b", l) for l in analyses),
          "analyses must contain at least one analysis statement")
    signals = a.get("signals") or []
    _need(isinstance(signals, list) and len(signals) <= 40, "signals: list, max 40")
    max_points = max(10, min(int(a.get("max_points") or 300), 2000))
    timeout = max(30, min(int(a.get("timeout") or 600), 3600))

    from virtuoso_bridge.virtuoso.schematic.netlist import export_schematic_netlist
    from virtuoso_bridge.spectre.runner import SpectreSimulator
    run = RUNS / ("%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:6]))
    run.mkdir(parents=True, mode=0o700)
    exp = export_schematic_netlist(_client(), lib, cell, run / "pkg")
    inp = Path(exp["input_file"] if isinstance(exp, dict) else exp.input_file)
    body = _clean_netlist(inp)
    model = CONF["models"][proc]
    net = ["simulator lang=spectre",
           'include "%s" section=%s' % (model["file"], corners[corner])]
    net += body + ["", "// ---- analyses from agent ----"] + analyses
    sim_file = inp.parent / "gw_sim.scs"
    sim_file.write_text("\n".join(net) + "\n")

    sim = SpectreSimulator.from_env(timeout=timeout, work_dir=run / "out")
    res = sim.run_simulation(sim_file, {})
    if not res.ok:
        errs = [redact(e)[:400] for e in (res.errors or [])[:10]]
        return redact("SIMULATION FAILED (%s/%s, %s %s)\n" % (lib, cell, proc, corner)
                      + "\n".join(errs or ["no error text"]))
    data = res.data or {}
    names = sorted(data)
    picked, missing = {}, []
    for s in signals:
        key = next((k for k in names if k == s), None) or \
            next((k for k in names if k.lower() == s.lower()), None) or \
            next((k for k in names if k.lower().endswith(":" + s.lower())
                  or k.lower().endswith("." + s.lower())), None)
        if key is None:
            missing.append(s)
        else:
            v = data[key]
            picked[s] = _resample(v, max_points) if isinstance(v, list) else _resample([v], 1)[0]
    axis = next((k for k in names if k.lower() in ("time", "freq", "dc", "sweep")), None)
    if axis and isinstance(data[axis], list):
        picked["_axis:" + axis] = _resample(data[axis], max_points)
    out = {"ok": True, "lib": lib, "cell": cell, "process": proc, "corner": corner,
           "signals": picked, "missing": missing,
           "available_signals": names[:300], "warnings": len(res.warnings or [])}
    text = json.dumps(out, separators=(",", ":"))
    if len(text) > MAX_JSON:
        text = text[:MAX_JSON] + '..."TRUNCATED: ask for fewer signals or max_points"'
    return redact(text)


S = {"type": "string"}
TOOLS = {
    "status": (t_status, "Check that Virtuoso is reachable.", {}, []),
    "device_catalog": (t_device_catalog,
                       "List device aliases, libraries, processes/corners and settable parameters.", {}, []),
    "list_cells": (t_list_cells, "List cells in an allowed design library.", {"lib": S}, ["lib"]),
    "schematic_build": (t_schematic_build,
        "Create or edit a schematic in a writable library. ops: "
        "{op:'inst',master:'nmos' or 'analogLib/vdc',name,x,y,orient} | "
        "{op:'wire',from_inst,from_term,to_inst,to_term} | "
        "{op:'pin',at_inst,at_term,name,direction} | {op:'label',inst,term,net}. "
        "fresh=true creates a new cell (replace=true to overwrite).",
        {"lib": S, "cell": S, "fresh": {"type": "boolean"}, "replace": {"type": "boolean"},
         "ops": {"type": "array", "items": {"type": "object"}}}, ["lib", "cell", "ops"]),
    "set_params": (t_set_params,
        "Set CDF parameters on one instance (runs PDK callbacks, then check+save). "
        "Names must be in param_allowlist; values like '1u', '60n', '4', or a design variable name.",
        {"lib": S, "cell": S, "inst": S, "params": {"type": "object"}}, ["lib", "cell", "inst", "params"]),
    "cell_info": (t_cell_info, "Views of a cell and its schematic pin names/directions.",
                  {"lib": S, "cell": S}, ["lib", "cell"]),
    "create_symbol": (t_create_symbol,
        "Generate the symbol view from a cell's schematic pins (writable library). "
        "replace=true to regenerate an existing symbol.",
        {"lib": S, "cell": S, "replace": {"type": "boolean"}}, ["lib", "cell"]),
    "check_save": (t_check_save, "Run Check and Save on a schematic; returns error/warning counts.",
                   {"lib": S, "cell": S}, ["lib", "cell"]),
    "simulate": (t_simulate,
        "Netlist a testbench schematic and run Spectre with the chosen process corner. "
        "analyses: Spectre statements only, e.g. 'tran1 tran stop=100n' / 'dc1 dc' / "
        "'ac1 ac start=1 stop=1G dec=20' / 'opts options temp=27' / 'save VOUT'. "
        "Returns the requested signals (resampled) and the list of available signal names.",
        {"lib": S, "cell": S, "process": S, "corner": S, "analyses": S,
         "signals": {"type": "array", "items": S}, "max_points": {"type": "integer"},
         "timeout": {"type": "integer"}}, ["lib", "cell", "analyses"]),
}


def _tool_defs() -> list[dict]:
    return [{"name": n, "description": d,
             "inputSchema": {"type": "object", "properties": p, "required": r}}
            for n, (_f, d, p, r) in TOOLS.items()]


# ------------------------------------------------------------------ MCP loop
def _send(obj: dict) -> None:
    _OUT.write(json.dumps(obj) + "\n")
    _OUT.flush()


def _call(name: str, args: dict) -> tuple[str, bool]:
    if name not in TOOLS:
        return "unknown tool", True
    try:
        return redact(TOOLS[name][0](args or {}))[:MAX_JSON + 200], False
    except (ValueError, KeyError) as e:
        return redact("refused: %s" % e)[:MAX_TEXT], True
    except Exception as e:
        _audit("exception", traceback.format_exc())
        return redact("error: %s: %s" % (type(e).__name__, e))[:MAX_TEXT], True


def main() -> None:
    _audit("start", {})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        mid, method = msg.get("id"), msg.get("method")
        params = msg.get("params") or {}
        if method == "initialize":
            _send({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "vb-gateway", "version": "0.2"}}})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": mid, "result": {"tools": _tool_defs()}})
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            _audit("call", {"tool": name, "args": args})
            text, is_err = _call(name, args)
            _audit("reply", {"tool": name, "error": is_err, "text": text})
            _send({"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": text}], "isError": is_err}})
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": mid, "result": {}})
        elif mid is not None:
            _send({"jsonrpc": "2.0", "id": mid,
                   "error": {"code": -32601, "message": "method not found"}})


if __name__ == "__main__":
    main()
