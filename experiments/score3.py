"""Hour-by-hour scoring on the third event with the functions of score.py. -> experiments-cranston.json"""
import json
import pandas as pd
import pipeline3 as P3
src = open("score.py", encoding="utf-8").read(); src = src[:src.index("# ------------------------------------------------------------------ Lilac")]
g = {"__name__": "x", "__file__": "score.py"}; exec(compile(src, "score", "exec"), g); U, metrics, located, belief, log = (g[k] for k in ("U", "metrics", "located", "belief", "log"))
R = P3.rules(); ref = pd.read_csv("reference-cranston.csv"); OUT = {}
D = {v: located(R, pd.read_csv(f"reports-cranston-{v}.csv")) for v in ("v1", "v2")}
rd = pd.read_csv("reading-cranston.csv"); rd["cause"] = "fire"; rd["raw_status"] = rd.status; rd["kind"] = "road"; D["read"] = located(R, rd)
# post hoc: a lift counts only if its text does not name another fire ("Cal Fire" is the agency, not a fire)
def foreign(texts, own): return texts.str.contains(rf"\b(?!{own}\b|Cal\b)[A-Z]\w+ Fire\b", regex=True)
own = D["v2"]; D["v2-ownlift"] = own[~((own.status == "AreaLift") & foreign(own.text, "Cranston"))]
OUT["lifts_dropped_by_the_scope_test"] = {e: int(foreign(x.text, e.capitalize()).sum()) for e in ("lilac", "saddleridge", "cranston") for x in [pd.read_csv(f"reports-{e}-v2.csv")] for x in [x[x.status == "AreaLift"]]}; log(OUT["lifts_dropped_by_the_scope_test"])
OUT["lifts"] = own[own.status == "AreaLift"].text.tolist()
OUT["located"] = {k: d.how.value_counts().to_dict() for k, d in D.items()}
H = list(range(U("2018-07-25T18:00"), U("2018-07-30T01:00") + 1, 3600)); segs = []
for r in ref.itertuples():
    e = R.locate(r.road, r[4], r.to, None, r.direction)[0]; segs.append((r.id, e, *[U(x) if isinstance(x, str) else None for x in (r.open_until, r.closed_from, r.closed_until, r.open_from)]))
OUT["reference"] = [{"id": i, "edges": len(e), "km": round(sum(R.G.edges[x]["length"] for x in e) / 1000, 1)} for i, e, *_ in segs]; log(OUT["reference"])
def truth(s, t): _, _, a, b, c, d = s; return False if t <= a else True if b <= t <= c else False if d and t >= d else None
OUT["hours"] = len(H); OUT["scored"] = {k: sum(truth(s, t) is w for s in segs for t in H) for k, w in (("closed", True), ("open", False))}; log(OUT["scored"])
res = {}
for v in ("v1", "v2", "v2-ownlift", "read"):
    for s in ("S0", "S1", "S2", "S4", "S4-direction", "S4-statuses", "S4-certainty", "S4-lift"):
        a = dict(tp=0, fp=0, fn=0, tn=0); ae = dict(a); per = {k[0]: "" for k in segs}
        for t in H:
            bl = belief(R, D[v], t, s)[0]
            for k in segs:
                w = truth(k, t); p = bool(k[1] & bl); per[k[0]] += "." if w is None else {(1, 1): "C", (1, 0): "m", (0, 1): "x", (0, 0): "o"}[(int(w), int(p))]
                if w is None: continue
                a["tp" if w and p else "fn" if w else "fp" if p else "tn"] += 1
                for e in k[1]: ae["tp" if w and e in bl else "fn" if w else "fp" if e in bl else "tn"] += 1
        res[f"{s}-{v}"] = {"stretch": metrics(a), "edge": metrics(ae), "timeline": per}; m = res[f"{s}-{v}"]["stretch"]
        log(f"{s}-{v}", [m[k] for k in ("tp", "fp", "fn", "tn", "recall", "specificity", "balanced_accuracy", "mcc")], "edge", res[f"{s}-{v}"]["edge"]["balanced_accuracy"])
OUT["results"] = res; json.dump(OUT, open("experiments-cranston.json", "w"), indent=1)
for s in ("S4-v2", "S4-v2-ownlift", "S1-read", "S4-read"):
    for i, l in res[s]["timeline"].items(): print(s, i, l)
