"""Follow-up measurements on the same inputs as score.py -> extra.json"""
import json, contextlib, re
src = open("score.py", encoding="utf-8").read()
src = src[:src.index("# ------------------------------------------------------------------ many-origin")]
ns = {"__name__": "x", "__file__": "score.py"}; exec(compile(src, "score", "exec"), ns)
g = ns; R, HOURS, LIL, G_AT, ST, metrics, log = (g[k] for k in ("RL", "HOURS", "LIL", "G_AT", "ST", "metrics", "log"))
nsx = g["ns"]; pd = g["pd"]; X = {}
def ev(fn, ref=G_AT, hours=HOURS):
    a = dict(tp=0, fp=0, fn=0, tn=0); b = dict(a)
    for t in hours:
        bl = fn(t)
        for e, (x, _) in ref[t].items(): a["tp" if x == "Closed" and e in bl else "fn" if x == "Closed" else "fp" if e in bl else "tn"] += 1
        for k in ST:
            lab = [ref[t][e][0] for e in k if e in ref[t]]
            if lab: c, p = "Closed" in lab, bool(k & bl); b["tp" if c and p else "fn" if c else "fp" if p else "tn"] += 1
    return {"edge": metrics(a), "stretch": metrics(b)}
def cfg(v, d, s, c, l):
    return lambda t: {e for e, z in R.resolve_states(g["reps"](LIL[v], t, d, s), t, use_certainty=c, use_lift=l).items() if z[0] == "Closed"}
X["components"] = {n: ev(cfg("v2", *z)) for n, z in {"none": (0, 0, 0, 0), "+direction": (1, 0, 0, 0), "+statuses": (0, 1, 0, 0), "+certainty": (0, 1, 1, 0), "+lift": (0, 0, 0, 1),
    "statuses+lift": (0, 1, 0, 1), "all": (1, 1, 1, 1)}.items()}
for k, z in X["components"].items(): print(k, {q: (z[q]["tp"], z[q]["fp"], z[q]["balanced_accuracy"]) for q in z})
nolift = {t: R.resolve_states(g["gold"], t, use_lift=False) for t in HOURS}; latest = {t: R.resolve_states(g["gold"], t, use_certainty=False, use_lift=False) for t in HOURS}
X["reference_variants"] = {n: {s: ev(lambda t: g["belief"](R, LIL["v2"], t, s)[0], ref) for s in ("S1", "S2", "S4")} for n, ref in (("no lift rule", nolift), ("latest wins", latest))}
for n, z in X["reference_variants"].items(): print(n, {s: [z[s]["stretch"][q] for q in ("tp", "fp", "fn", "tn", "balanced_accuracy", "mcc")] for s in z})
for v in ("v1", "v2"):
    L = LIL[v]; inn = L[L.road.isin(R.road_edges.keys())]
    X["located_" + v] = {"road_reports": len(L), "network_road": len(inn), "no_road": int(L.road.isna().sum()), "lifts": int((L.status == "AreaLift").sum()), **inn.how.value_counts().to_dict(), "hedged": int((L.certainty == "hedged").sum())}
    print(v, X["located_" + v]); print(L[L.status == "AreaLift"][["ts", "source_type", "text"]].assign(ts=lambda d: d.ts.map(g["iso"]), text=lambda d: d.text.str[:150]).to_string())
U = g["U"]; t1 = U("2017-12-08T18:00"); bl = g["belief"](R, LIL["v2"], t1, "S4")[0]; ref = {e for e, z in G_AT[t1].items() if z[0] == "Closed"}; h76 = R.road_edges["CA 76"]; o395 = R.road_edges["Old Highway 395"]
X["8dec18"] = {"graph": len(bl), "graph_76": len(bl & h76), "graph_395": len(bl & o395), "reference": len(ref), "common": len(bl & ref), "only_ref": len(ref - bl), "only_ref_395": len((ref - bl) & o395), "only_graph": len(bl - ref), "only_graph_labelled": len((bl - ref) & set(G_AT[t1])),
  "km_graph": round(sum(R.G.edges[e]["length"] for e in bl) / 1000, 1)}
prev = bl & h76; X["h76"] = []
for r in LIL["v2"][(LIL["v2"].road == "CA 76") & LIL["v2"].how.isin(["segment", "at"])].itertuples(): X["h76"].append([g["iso"](r.ts), r.status, str(r[LIL["v2"].columns.get_loc("from") + 1]), str(r.to), str(r.at), len(r.ed), r.text[:90]])
print(X["8dec18"]); [print(x) for x in X["h76"]]
last = U("2017-12-11T18:00"); nl = cfg("v2", 1, 1, 1, 0)
X["h76_end"] = {"closed_before": len(h76 & nl(U("2017-12-10T23:00"))), "closed_without_lift_at_end": len(h76 & nl(last)), "closed_with_lift_at_end": len(h76 & cfg("v2", 1, 1, 1, 1)(last))}; print(X["h76_end"])
for k in ST: print(g["names"].get(k), len(k), "".join({(1,1): "C", (1,0): "m", (0,1): "x", (0,0): "o"}[(int("Closed" in [G_AT[t][e][0] for e in k if e in G_AT[t]]), int(bool(k & g["belief"](R, LIL["v2"], t, "S4")[0])))] if any(e in G_AT[t] for e in k) else "." for t in HOURS))
# recall of facts with the revised extraction (the published matching code)
sc = (g["P"].CODE / "lilac_score.py").read_text(encoding="utf-8"); sc = sc[:sc.index("# ================================================================== locate reports")]
for v in ("v1", "v2"):
    s2 = sc.replace('rep = pd.read_csv(OUT / "reports.csv")', f'rep = pd.read_csv(r"{g["HERE"] / f"reports-lilac-{v}.csv"}")'); n2 = {"__name__": "s", "__file__": str(g["P"].CODE / "lilac_score.py")}; exec(compile(s2, "s", "exec"), n2)
    X["fact_recall_" + v] = n2["fact_recall"]; print(v, n2["fact_recall"])
json.dump(X, open("extra.json", "w"), indent=1)
