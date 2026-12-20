"""Run a SKILL file in a batch (nograph) Virtuoso so work does not depend on the interactive CIW."""
import os, subprocess, tempfile
SCR = "/tmp/claude-1001/-home-arehman/cf990e73-aba1-436f-bb00-9bc675a92e49/scratchpad"


def run_skill(path, timeout=600):
    wrap = os.path.join(SCR, "ng_" + os.path.basename(path))
    log = wrap + ".log"
    open(wrap, "w").write(f'errset(load("{path}") t)\nprintf("NG_DONE\\n")\nexit()\n')
    r = subprocess.run(["virtuoso", "-nograph", "-replay", wrap, "-log", log], cwd="~/Cadence_Work",
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
    txt = open(log, errors="ignore").read() if os.path.exists(log) else ""
    errs = [l for l in txt.splitlines() if l.startswith("\\e") or "*Error*" in l]
    return dict(rc=r.returncode, errors=errs[-10:], done="NG_DONE" in txt, log=log)
