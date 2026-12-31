"""Builds the graphs of the revised experiment with code/lilac_kg.py (read, not changed), runs the
SHACL rules and validation, and compares the edge states with the procedural rules. -> kg-check.json"""
import json, sys, tempfile, time
from pathlib import Path
import pandas as pd
import pipeline as P, carriageway
sys.path.insert(0, str(P.CODE))
import lilac_rules as RL
carriageway.install(RL)
import lilac_kg as K
K.OUT = Path(tempfile.mkdtemp())
from datetime import datetime, timezone
U = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
H = list(range(U("2017-12-07T21:00"), U("2017-12-11T18:00") + 1, 10800)); out = {}
gold = P.ROOT / "results/lilac/gold-annotation.csv"; rd = pd.read_csv
def rows(name):
    f = str(P.HERE / "reports-lilac-v2.csv") if name == "system" else str(gold)
    K.pd.read_csv = lambda *_a, **_k: rd(f)
    return K.system_rows() if name == "system" else K.gold_rows()
old = json.loads((P.HERE / "kg-check.json").read_text(encoding="utf-8")) if "--states" in sys.argv else {}   # --states: compare states again, keep the validation
for name in ("reference", "system"):
    # a lift ends only strictly earlier closures, so the program code must see it first at equal times
    R = sorted(rows(name), key=lambda r: r["kind"] != "lift"); kg = K.build(name, R); print(name, kg.n_obs, len(kg.g), kg.rule_seconds, flush=True)
    viol = old[name]["violations"] if old else kg.validate(); same = diff = 0; ex = []
    for t in H:
        a, b = kg.edge_states(t), K.python_states(R, t); print(t, len(a), flush=True)
        for e in set(a) | set(b):
            x, y = a.get(e, (None,))[0], b.get(e)
            if x == y: same += 1
            else: diff += 1; ex.append([t, str(e), x, y])
    out[name] = {"observations": kg.n_obs, "skipped": kg.skipped, "triples": len(kg.g), "derived": kg.derived, "rule_seconds": old[name]["rule_seconds"] if old else kg.rule_seconds,
        "supersedes": len(set(kg.g.triples((None, K.EM.directlySupersedes, None)))), "validUntil": len(set(kg.g.triples((None, K.EM.validUntil, None)))),
        "lift_derived": len(set(kg.g.subjects(K.EM.certainty, K.EM.LiftInferred))), "violations": viol, "moments": len(H), "agree": same, "differ": diff, "examples": ex[:5]}
    print(json.dumps(out[name]), flush=True)
    (P.HERE / "kg-check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("finished")
