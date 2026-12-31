"""Which shelters cause the wrong choices in the routing test -> route-detail.json"""
import json
from collections import Counter
s = open("score.py", encoding="utf-8").read(); s = s[:s.index("# ------------------------------------------------------------------ certainty test")]
g = {"__name__": "x", "__file__": "score.py"}; exec(compile(s, "score", "exec"), g)
out = {}
for st, v in (("S2", "v2"), ("S4", "v2")):
    c, d = Counter(), Counter()
    for t in g["RT"]:
        bl, pen = g["B"][st, v, t]; D, s_, p = g["plans"](bl, pen, g["shelters_ok"](v, t, g["SH"][v])); ok = g["truth_best"][t][1]
        for o in g["ORI"]:
            if o in p:
                k = s_[p[o][0]]
                if k not in ok: c[k] += 1; d[k + " " + g["iso"](t)[:2]] += 1
    out[st] = {"by_shelter": c, "by_day": d}
out["system_states"] = {g["iso"](t): {k: [g["ns"]["shelter_state"](g["SH"]["v2"], k, t), g["ns"]["shelter_state"](g["ns"]["g_sh"], k, t)] for k in g["ns"]["SHELTERS"]} for t in g["RT"][::4]}
# road value alone: every strategy gets the shelter states of the reference
res = {}
for st, v in (("S0", "v2"), ("S1", "v2"), ("S2", "v2"), ("S4", "v2")):
    a = Counter(); ex = []
    for t in g["RT"]:
        bl, pen = g["B"][st, v, t] if (st, v, t) in g["B"] else (set(), set()); gbl, ok, best = g["truth_best"][t]; D, s_, p = g["plans"](bl, pen, ok)
        for o in g["ORI"]:
            a["n"] += 1
            if o not in p: a["no_route"] += 1; continue
            q = p[o]; cr = any((y, x, D[x][y]["key"]) in gbl for x, y in zip(q, q[1:])); a["crosses"] += cr; a["good"] += not cr
            if not cr and o in best: ex.append(sum(D[x][y]["l"] for x, y in zip(q, q[1:])) - best[o])
    res[st] = {**a, "good_share": round(a["good"] / a["n"], 3), "extra_km": round(sum(ex) / len(ex) / 1000, 2)}
out["reference_shelters"] = res
json.dump(out, open("route-detail.json", "w"), indent=1); print(json.dumps(out))
