import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.expanduser("~/atelier_repro/scripts"))
import tx_opamp as tx
tag = sys.argv[1]
st = json.load(open(os.path.expanduser(f"~/atelier_repro/runs/{tag}/state.json")))
best = [d for d in st["designs"] if d["label"] == st["summary"]["topology"]][0]
print(best["structure"]); print({k: float(f"{v:.3g}") for k, v in best["params"].items()})
print("behav:", {k: round(v, 2) for k, v in best["metrics"].items() if isinstance(v, float)})
(dev, pas), phys = tx.map_behavioral(best["params"], 10)
IB = pas["Iref"]
pas["MR"] = tx.triode_R(pas["R1"])
for k, v in dev.items(): print(k, v)
print(pas)
sub = tx.subckt(dev, pas)
wd = os.path.expanduser(f"~/atelier_repro/runs/tx_{tag}")
base = tx.run(tx.testbench(sub, 10, IB), wd, "ac")
m = tx.measure(base, 10); m["area_um2"] = tx.area_um2(dev, pas)
print("tx:", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()})
