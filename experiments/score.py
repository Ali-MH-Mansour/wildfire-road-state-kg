"""Hour-by-hour scoring on both events, many-origin routing on the Lilac network, and the
controlled test of the certainty order. Writes experiments.json next to this file."""
import json, random, sys, time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import networkx as nx, pandas as pd
import pipeline as P, carriageway
HERE = P.HERE; T0 = time.time()
sys.path.insert(0, str(P.CODE))
U = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%d %H:%M")
out = {}
def log(*a): print(round(time.time() - T0), *a, flush=True)

def metrics(a):
    tp, fp, fn, tn = (a[k] for k in ("tp", "fp", "fn", "tn"))
    se = tp / (tp + fn) if tp + fn else None; sp = tn / (tn + fp) if tn + fp else None
    den = ((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)) ** .5
    r = lambda x: None if x is None else round(x, 3)
    return {**a, "precision": r(tp / (tp + fp)) if tp + fp else None, "recall": r(se), "specificity": r(sp),
            "balanced_accuracy": r((se + sp) / 2) if None not in (se, sp) else None,
            "f1": r(2 * tp / (2 * tp + fp + fn)) if tp else 0.0, "mcc": r((tp * tn - fp * fn) / den) if den else None}

def located(R, rep):
    # a lift ends only strictly earlier closures (rule 1, ?a < ?L), so at equal times it goes first
    rd = rep[rep.kind == "road"].assign(_o=lambda d: d.status != "AreaLift").sort_values(["ts", "_o"], kind="stable").drop(columns="_o")
    e1, how, e2 = [], [], []
    for _, r in rd.iterrows():
        e, h = R.locate(r["road"], r["from"], r["to"], r["at"], r["direction"])
        e1.append(e); how.append(h); e2.append(R.locate(r["road"], r["from"], r["to"], r["at"], None)[0])
    rd["ed"], rd["how"], rd["ea"] = e1, how, e2
    if "raw_status" in rd: rd["raw_status"] = rd.raw_status.fillna(rd.status)
    return rd

def reps(rd, t, direction=True, status=True, cert=True):
    x = rd[rd.ts <= t]
    return [{"ts": r.ts, "edges": r.ed if direction else r.ea, "status": r.status if status or r.status == "AreaLift" else r.raw_status,
             "certainty": r.certainty if cert and status else "stated" if not cert or r.certainty != "hedged" else "hedged", "cause": r.cause} for r in x.itertuples()]

def belief(R, rd, t, s):
    """(closed edges, penalised edges)"""
    if s == "S0": return set(), set()
    if s == "S1":
        x = rd[(rd.ts <= t) & (rd.raw_status == "Closed")]
        b = set()
        for q in set(x.road.dropna()): b |= R.road_edges.get(q, set())
        return b, set()
    if s.startswith("S4-"):
        k = s[3:]
        st = R.resolve_states(reps(rd, t, k != "direction", k != "statuses"), t, use_certainty=k != "certainty", use_lift=k != "lift")
        return {e for e, v in st.items() if v[0] == "Closed"}, set()
    if s == "S2":
        st = R.resolve_states(reps(rd, t, False, False), t, use_certainty=False, use_lift=False)
        return {e for e, v in st.items() if v[0] == "Closed"}, set()
    st = R.resolve_states(reps(rd, t), t)
    pen = {e for e, v in st.items() if v[0] in ("PartialClosure", "Uncertain")}
    seen = rd[rd.ts <= t]; lifts = seen[seen.status == "AreaLift"].ts
    un = seen[seen.how.isin(["none", "unresolved"]) & seen.road.isin(R.road_edges.keys())]
    for q, d in un.groupby("road"):
        z = d.iloc[-1]
        if z.status in ("Closed", "PartialClosure", "Uncertain") and not (lifts > z.ts).any(): pen |= R.road_edges[q] - set(st)
    return {e for e, v in st.items() if v[0] == "Closed"}, pen

# ------------------------------------------------------------------ Lilac
import contextlib, io
src = (P.CODE / "lilac_score.py").read_text(encoding="utf-8")
src = src[:src.index("# ================================================================== the KG")] + \
      src[src.index("# ================================================================== C. evacuation choice"):src.index("def weighted(")]
import lilac_rules as RL
carriageway.install(RL)
ns = {"__name__": "score", "__file__": str(P.CODE / "lilac_score.py")}
exec(compile(src, "lilac_score", "exec"), ns)
gold = sorted(ns["gold_reports"](True), key=lambda g: (g["ts"], g["status"] != "AreaLift"))
REP = {(e, v): pd.read_csv(HERE / f"reports-{e}-{v}.csv") for e in ("lilac", "saddleridge") for v in ("v1", "v2")}
LIL = {v: located(RL, REP["lilac", v]) for v in ("v1", "v2")}
HOURS = list(range(U("2017-12-07T21:00"), U("2017-12-11T18:00") + 1, 3600))
STR = [("S0", "v1"), ("S1", "v1"), ("S2", "v1"), ("S4", "v1"), ("S1", "v2"), ("S2", "v2"), ("S4", "v2")] + [("S4-" + k, "v2") for k in ("direction", "statuses", "certainty", "lift")]
G_AT = {t: RL.resolve_states(gold, t) for t in HOURS}
log("lilac ready", len(HOURS), "hours")
edge = {}; stretch = {}; B = {}
# stretches: the distinct located segments of the reference
ST = {}
for g in gold:
    if g["edges"]: ST.setdefault(frozenset(g["edges"]), None)
names = {}
gr = ns["g_road"]; 
for r in gr[gr.hour_level].itertuples():
    if r.edges: names.setdefault(frozenset(r.edges), f"{r.entity} {r.direction if isinstance(r.direction, str) else 'both'}")
out["lilac_stretches"] = [{"road": names.get(k), "edges": len(k)} for k in ST]
CL = defaultdict(dict)
for s, v in STR:
    a = dict(tp=0, fp=0, fn=0, tn=0); per = defaultdict(lambda: dict(tp=0, fp=0, fn=0, tn=0)); b2 = dict(tp=0, fp=0, fn=0, tn=0)
    for t in HOURS:
        bl, pen = belief(RL, LIL[v], t, s); B[s, v, t] = (bl, pen)
        for e, (x, _) in G_AT[t].items():
            k = "tp" if x == "Closed" and e in bl else "fn" if x == "Closed" else "fp" if e in bl else "tn"
            a[k] += 1
        for k in ST:
            lab = [G_AT[t][e][0] for e in k if e in G_AT[t]]
            if not lab: continue
            c = "Closed" in lab; p = bool(k & bl)
            q = "tp" if c and p else "fn" if c else "fp" if p else "tn"; b2[q] += 1; per[names[k]][q] += 1; CL[s, v].setdefault(k, dict(tp=0, fp=0, fn=0, tn=0))[q] += 1
    edge[f"{s}-{v}"] = metrics(a); stretch[f"{s}-{v}"] = {**metrics(b2), "by_road": per}
out["lilac_hourly"] = {"hours": len(HOURS), "edge": edge, "stretch": stretch}
for k in edge: log("LILAC edge", k, {m: edge[k][m] for m in ("tp", "fp", "fn", "tn", "recall", "specificity", "balanced_accuracy", "f1", "mcc")})
for k in stretch: log("LILAC stretch", k, {m: stretch[k][m] for m in ("tp", "fp", "fn", "tn", "recall", "specificity", "balanced_accuracy", "mcc")})

rnd = random.Random(1); KL = list(ST); D_ = []
def ba(keys, c):
    z = {q: sum(CL[c].get(k, {}).get(q, 0) for k in keys) for q in ("tp", "fp", "fn", "tn")}
    return (z["tp"] / (z["tp"] + z["fn"]) + z["tn"] / (z["tn"] + z["fp"])) / 2 if z["tp"] + z["fn"] and z["tn"] + z["fp"] else None
for _ in range(5000):
    ks = [rnd.choice(KL) for _ in KL]; x, y = ba(ks, ("S4", "v2")), ba(ks, ("S2", "v2"))
    if None not in (x, y): D_.append(x - y)
D_.sort(); out["bootstrap_S4_minus_S2_v2_stretch_BA"] = {"stretches": len(KL), "mean": round(sum(D_) / len(D_), 3), "ci95": [round(D_[int(.025 * len(D_))], 3), round(D_[int(.975 * len(D_))], 3)]}
log(out["bootstrap_S4_minus_S2_v2_stretch_BA"], out["lilac_stretches"])
# ------------------------------------------------------------------ many-origin routing
Gx = RL.G; ref_edges = {e for g in gold for e in g["edges"]}
ref_nodes = {n for e in ref_edges for n in e[:2]}
und = Gx.to_undirected(as_view=False)
near = set(nx.multi_source_dijkstra_path_length(und, ref_nodes, cutoff=3000, weight="length"))
REVX = {}
def shelters_ok(v, t, rows): return [k for k in ns["SHELTERS"] if ns["shelter_state"](rows, k, t) not in ("Closed", "Full")]
def shrows(v):
    d = REP["lilac", v]; d = d[d.kind == "shelter"]; d = d.assign(n=d.shelter.map(ns["norm_shelter"]))
    return d[d.status.isin(["Open", "Closed", "Full"])]
SH = {v: shrows(v) for v in ("v1", "v2")}
def digraph(bl, pen):
    D = nx.DiGraph()
    for u, w, k, d in Gx.edges(keys=True, data=True):
        if (u, w, k) in bl: continue
        c = d["length"] * (3.0 if (u, w, k) in pen else 1.0)
        if not D.has_edge(w, u) or D[w][u]["c"] > c: D.add_edge(w, u, c=c, l=d["length"], key=k)   # reversed
    return D
def plans(bl, pen, cands):
    D = digraph(bl, pen); src_ = {ns["node"][k]: k for k in cands if ns["node"][k] in D}
    dist, path = nx.multi_source_dijkstra(D, set(src_), weight="c") if src_ else ({}, {})
    return D, src_, path
base_D, base_s, base_p = plans(set(), set(), list(ns["SHELTERS"]))
ORI = sorted(n for n in near if n in base_p)
ev = {}; RT = [t for t in HOURS if (t - HOURS[0]) % 10800 == 0]
out["routing_setup"] = {"origins": len(ORI), "moments": len(RT), "cutoff_m": 3000, "shelters": list(ns["SHELTERS"])}
log("origins", len(ORI), "moments", len(RT))
CONF = [("S0", "v1", False), ("S1", "v1", False), ("S1", "v1", True), ("S2", "v1", False), ("S2", "v1", True), ("S4", "v1", True), ("S2", "v2", True), ("S4", "v2", True)]
truth_best = {}
for t in RT:   # shortest allowed trip under the reference itself
    bl = {e for e, x in G_AT[t].items() if x[0] == "Closed"}
    ok = [k for k in ns["SHELTERS"] if ns["shelter_state"](ns["g_sh"], k, t) not in ("Closed", "Full")]
    D, s_, p = plans(bl, set(), ok); truth_best[t] = (bl, ok, {o: sum(D[a][b]["l"] for a, b in zip(p[o], p[o][1:])) for o in ORI if o in p})
for s, v, sh in CONF:
    c = defaultdict(int); extra = []; 
    for t in RT:
        bl, pen = B[s, v, t]; D, s_, p = plans(bl, pen, shelters_ok(v, t, SH[v]) if sh else list(ns["SHELTERS"]))
        gbl, ok, best = truth_best[t]
        for o in ORI:
            c["n"] += 1
            if o not in p: c["no_route"] += 1; continue
            q = p[o]; cr = any((b, a, D[a][b]["key"]) in gbl for a, b in zip(q, q[1:])); un = s_[q[0]] not in ok
            c["crosses"] += cr; c["shelter"] += un; c["good"] += not (cr or un)
            if not (cr or un) and o in best: extra.append(sum(D[a][b]["l"] for a, b in zip(q, q[1:])) - best[o])
    ev[f"{s}-{v}{'+sh' if sh else ''}"] = {**{k: c[k] for k in ("n", "no_route", "crosses", "shelter", "good")}, "good_share": round(c["good"] / c["n"], 3),
        "mean_extra_km_of_good": round(sum(extra) / max(1, len(extra)) / 1000, 2)}
    log("ROUTES", s, v, sh, ev[f"{s}-{v}{'+sh' if sh else ''}"])
out["routing"] = ev

# ------------------------------------------------------------------ certainty test
# At random hours a hedged message about one reference stretch is added to the real stream.
# With probability q it states what the reference says, otherwise the opposite.
def run(q, rate, seed, order, stretches):
    rnd = random.Random(seed); n = int(rate * len(stretches) * len(HOURS) / 24); inj = []
    for _ in range(n):
        k = rnd.choice(stretches); t = rnd.choice(HOURS); lab = [G_AT[t][e][0] for e in k if e in G_AT[t]]
        if not lab: continue
        true = "Closed" if "Closed" in lab else "Open"; say = true if rnd.random() < q else ("Open" if true == "Closed" else "Closed")
        inj.append({"ts": t - rnd.randrange(3600), "edges": k, "status": say, "certainty": "hedged", "cause": "fire"})
    base = reps(LIL["v2"], HOURS[-1]); a = dict(tp=0, fp=0, fn=0, tn=0)
    if order == "ignore": inj = []
    for t in HOURS[::3]:
        st = RL.resolve_states(base + inj, t, use_certainty=order == "order")
        for e, (x, _) in G_AT[t].items():
            c = x == "Closed"; p = e in st and st[e][0] == "Closed"; a["tp" if c and p else "fn" if c else "fp" if p else "tn"] += 1
    return metrics(a)
KS = list(ST); cert = {}
for q in (0.0, .25, .5, .75, 1.0):
    for order in ("order", "latest"):
        m = [run(q, 2, sd, order, KS)["balanced_accuracy"] for sd in range(20)]
        cert[f"q={q} {order}"] = {"mean": round(sum(m) / len(m), 3), "min": min(m), "max": max(m)}
    log("CERT", q, cert[f"q={q} order"], cert[f"q={q} latest"])
out["certainty"] = {"messages_per_stretch_per_day": 2, "seeds": 20, "no_injection": run(0, 0, 0, "order", KS)["balanced_accuracy"], "results": cert}

# ------------------------------------------------------------------ second event
R = carriageway.install(P.rules("saddleridge")); ref = pd.read_csv(HERE / "reference-saddleridge.csv")
SAD = {v: located(R, REP["saddleridge", v]) for v in ("v1", "v2")}
rd = pd.read_csv(HERE / "reading-saddleridge.csv"); rd["cause"] = "fire"; rd["raw_status"] = rd.status; rd["kind"] = "road"
L = located(R, rd)
for i, r in L.iterrows():
    if r.extent == "whole": w_ = set(R.road_edges[r.road]); L.at[i, "ed"] = w_; L.at[i, "ea"] = w_; L.at[i, "how"] = "whole"
L.loc[L.certainty == "hedged", "status"] = "Uncertain"
SAD["read"] = L; out["saddle_reading"] = {"reports": len(L), "located": L.how.value_counts().to_dict()}
H2 = list(range(U("2019-10-11T05:00"), U("2019-10-12T18:00") + 1, 3600)); segs = []
for r in ref.itertuples():
    e = R.locate(r.road, r[4], r.to, None, r.direction)[0]
    segs.append((r.id, e, *[U(x) if isinstance(x, str) else None for x in (r.open_until, r.closed_from, r.closed_until, r.open_from)]))
out["saddle_reference"] = [{"id": i, "edges": len(e), "km": round(sum(R.G.edges[x]["length"] for x in e) / 1000, 1)} for i, e, *_ in segs]
log(out["saddle_reference"])
def truth(g, t):
    _, _, a, b, c, d = g
    return False if t <= a else True if b <= t <= c else False if d and t >= d else None
res = {}; tl = {}
for s, v in STR + [(q, "read") for q in ("S1", "S2", "S4", "S4-direction", "S4-certainty", "S4-lift")]:
    a = dict(tp=0, fp=0, fn=0, tn=0); ae = dict(a); per = {}
    for g in segs:
        line = ""
        for t in H2:
            w = truth(g, t); bl = B.setdefault(("sad", s, v, t), belief(R, SAD[v], t, s)[0] if ("sad", s, v, t) not in B else None); p = bool(g[1] & bl)
            line += "." if w is None else {(1, 1): "C", (1, 0): "m", (0, 1): "x", (0, 0): "o"}[(int(w), int(p))]
            if w is None: continue
            a["tp" if w and p else "fn" if w else "fp" if p else "tn"] += 1
            for e in g[1]: ae["tp" if w and e in bl else "fn" if w else "fp" if e in bl else "tn"] += 1
        per[g[0]] = line
    res[f"{s}-{v}"] = {"stretch": metrics(a), "edge": metrics(ae), "timeline": per}
    m = res[f"{s}-{v}"]["stretch"]; log("SADDLE", s, v, {k: m[k] for k in ("tp", "fp", "fn", "tn", "recall", "specificity", "balanced_accuracy", "f1", "mcc")}, "edge BA", res[f"{s}-{v}"]["edge"]["balanced_accuracy"])
out["saddleridge_hourly"] = {"hours": len(H2), "results": res}
for s in ("S4-v2", "S1-read", "S2-read", "S4-read"): 
    for i, l in res[s]["timeline"].items(): print(s, i, l)
(HERE / "experiments.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
log("done")
