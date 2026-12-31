"""Score extraction and evacuation strategies against the reference
labels (results/lilac/gold-annotation.csv).

Input : results/lilac/reports.csv, results/lilac/gold-annotation.csv, data/lilac_area.graphml
Output: results/lilac/score-summary.json

A. Fact recall    : did the extractor find each reference fact (entity, then status)?
B. Edge states    : at each snapshot, which reference-labelled road edges does each
                    strategy treat as blocked? (precision / recall of "blocked")
C. Evacuation     : each origin picks the nearest shelter it believes available, on the
                    road graph it believes; the choice is judged on the reference state
                    (shelter really available? route crosses a reference closure?).

Strategies
  S0 no information
  S1 whole road removed once any closure of it is reported (pre-ontology statuses)
  S2 localised + latest wins (pre-ontology statuses, no direction)
  S3 S2 + unlocalised closures as a length penalty
  S4 ontology rules: directed edges, PartialClosure/Uncertain as penalty, certainty-
     ordered supersession, scoped AreaLift, Full/Closed shelters not destinations

Only gold labels with scoring == scored are used. Unlabelled edges are unknown and are
never counted (the reference facts are a sample, not a census).
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone

import networkx as nx
import osmnx as ox
import pandas as pd

from lilac_rules import G, ROOT, by_direction, locate, resolve_states, road_edges

OUT = ROOT / "results" / "lilac"
PENALTY = 3.0
FULL_TTL = 24 * 3600
PST = timedelta(hours=-8)

rep = pd.read_csv(OUT / "reports.csv")
gold = pd.read_csv(OUT / "gold-annotation.csv")
gold = gold[(gold.scoring == "scored") & gold.status.notna()].copy()


def epoch(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())


def interval(row):
    a, b = row["report_interval_utc"].split("/")
    return epoch(a), epoch(b)


gold["t0"], gold["t1"] = zip(*gold.apply(interval, axis=1))
gold["hour_level"] = gold.eval_scope.str.contains("hour")


def norm_shelter(x):
    x = str(x).lower().replace("the ", "").replace("great oaks", "great oak").replace("oside", "oceanside")
    x = x.replace("stagecoach community center", "stagecoach community park")
    x = x.replace("pachenga", "pechanga")
    return re.sub(r"\s+", " ", x).strip()


# ================================================================== A. fact recall
def window_hit(ts, g):
    if g["time_precision"] == "minute":
        return abs(ts - g["t0"]) <= 3 * 3600
    if g["t1"] <= g["t0"]:                       # approximate time given in the text ("about 4 pm")
        return abs(ts - g["t0"]) <= 12 * 3600
    return g["t0"] <= ts < g["t1"]


recall = []
roads_rep = rep[rep.kind == "road"]
shel_rep = rep[rep.kind == "shelter"].assign(n=lambda d: d.shelter.map(norm_shelter))
for _, g in gold.iterrows():
    if g["category"] == "shelter":
        name = norm_shelter(g["entity"])
        cand = shel_rep[shel_rep.n.str.contains(re.escape(name))]
    elif g["entity"] == "ALL":
        cand = roads_rep[roads_rep.status == "AreaLift"]
    else:
        ent = g["entity"]
        cand = roads_rep[roads_rep.road == ent]
    cand = cand[[window_hit(t, g) for t in cand.ts]] if len(cand) else cand
    recall.append({"ann_id": g["ann_id"], "category": g["category"], "status": g["status"],
                   "entity_found": len(cand) > 0,
                   "status_found": bool((cand.status == g["status"]).any())})
REC = pd.DataFrame(recall)


def rate(df, col):
    return {"n": len(df), "found": int(df[col].sum()), "rate": round(df[col].mean(), 3) if len(df) else None}


fact_recall = {
    cat: {"entity": rate(d, "entity_found"), "entity+status": rate(d, "status_found")}
    for cat, d in REC.groupby("category")}
fact_recall["by_status"] = {s: rate(d, "status_found") for s, d in REC.groupby("status")}

# ================================================================== locate reports
def locate_df(df, use_direction):
    out = []
    for _, r in df.iterrows():
        road = r.get("entity", r.get("road"))
        edges, how = locate(road, r.get("from"), r.get("to"), r.get("at"),
                            r.get("direction") if use_direction else None)
        out.append((edges, how))
    return out


g_road = gold[gold.category.isin(["road", "out_of_area"])].copy()
g_road["edges"], g_road["how"] = zip(*locate_df(g_road, True))
g_road["cause"] = "fire"


def gold_reports(hour_level_only):
    d = g_road[g_road.hour_level] if hour_level_only else g_road
    return [{"ts": (r.t0 if r.time_precision == "minute" else r.t1), "edges": r.edges, "status": r.status,
             "certainty": r.certainty, "cause": "fire"} for r in d.itertuples()]


s_road = rep[rep.kind == "road"].copy()
s_road["edges_dir"], s_road["how"] = zip(*locate_df(s_road, True))
s_road["edges_any"] = [e for e, _ in locate_df(s_road, False)]


def sys_reports(t, ontology):
    seen = s_road[s_road.ts <= t]
    out = []
    for r in seen.itertuples():
        if ontology:
            out.append({"ts": r.ts, "edges": r.edges_dir, "status": r.status, "certainty": r.certainty,
                        "cause": r.cause})
        else:
            out.append({"ts": r.ts, "edges": r.edges_any, "status": r.raw_status, "certainty": "stated",
                        "cause": r.cause})
    return out


# ================================================================== the KG
import lilac_kg  # noqa: E402

KG_SYS = lilac_kg.build("system", lilac_kg.system_rows())


def kg_belief(t):
    """S4-KG: edge and road states read from the rule-derived KG with SPARQL."""
    st = KG_SYS.edge_states(t)
    blocked = {e for e, (s, _) in st.items() if s == "Closed"}
    pen = {e for e, (s, _) in st.items() if s in ("PartialClosure", "Uncertain")}
    for rid, (s, _) in KG_SYS.road_states(t).items():
        if s in ("Closed", "PartialClosure", "Uncertain"):
            pen |= road_edges[rid] - set(st)
    return blocked, pen


def kg_shelter_ok(name, t):
    st = KG_SYS.shelter_states(t).get(lilac_kg.slug(norm_shelter(name)))
    return not st or st[0] not in ("ShelterClosed", "ShelterFull")


# ================================================================== strategy beliefs
def belief(t, strat):
    """Return (blocked_edges, penalised_edges)."""
    if strat == "S4-KG":
        return kg_belief(t)
    if strat == "S0":
        return set(), set()
    seen = s_road[s_road.ts <= t]
    if strat == "S1":
        blocked = set()
        for rid in set(seen[(seen.raw_status == "Closed") & seen.road.isin(road_edges.keys())].road):
            blocked |= road_edges[rid]
        return blocked, set()
    if strat in ("S2", "S3", "S2+sh"):
        st = resolve_states(sys_reports(t, False), t, use_certainty=False, use_lift=False)
        blocked = {e for e, (s, _) in st.items() if s == "Closed"}
        pen = set()
        if strat == "S3":
            unloc = seen[seen.how.isin(["none", "unresolved"]) & seen.road.isin(road_edges.keys())]
            last = unloc.sort_values("ts").groupby("road").raw_status.last()
            for rid, s in last.items():
                if s == "Closed":
                    pen |= road_edges[rid] - set(st)
        return blocked, pen
    st = resolve_states(sys_reports(t, True), t, use_certainty=True, use_lift=True)
    blocked = {e for e, (s, _) in st.items() if s == "Closed"}
    pen = {e for e, (s, _) in st.items() if s in ("PartialClosure", "Uncertain")}
    unloc = seen[seen.how.isin(["none", "unresolved"]) & seen.road.isin(road_edges.keys())]
    lifts = seen[seen.status == "AreaLift"].ts
    for rid, d in unloc.sort_values("ts").groupby("road"):
        last = d.iloc[-1]
        if last.status in ("Closed", "PartialClosure", "Uncertain") and not (lifts > last.ts).any():
            pen |= road_edges[rid] - set(st)
    return blocked, pen


STRATS = ["S0", "S1", "S2", "S3", "S2+sh", "S4", "S4-KG"]  # S2+sh: S2 plus naive shelter status (ablation)
SNAPS = ["2017-12-07T21:00", "2017-12-08T00:00", "2017-12-08T06:00", "2017-12-08T18:00",
         "2017-12-09T18:00", "2017-12-11T18:00"]
DAY_SNAPS = ["2017-12-08T08:00", "2017-12-09T08:00", "2017-12-10T08:00", "2017-12-11T08:00"]


# ================================================================== B. edge states
def edge_scores(snaps, hour_level_only):
    agg = {s: {"tp": 0, "fp": 0, "fn": 0, "tn": 0} for s in STRATS}
    labelled_total = 0
    for snap in snaps:
        t = epoch(snap)
        gst = resolve_states(gold_reports(hour_level_only), t)
        labelled_total += len(gst)
        for s in STRATS:
            blocked, _ = belief(t, s)
            for e, (st, _) in gst.items():
                truth, pred = st == "Closed", e in blocked
                agg[s]["tp" if truth and pred else "fn" if truth else "fp" if pred else "tn"] += 1
    for s, a in agg.items():
        p = a["tp"] / (a["tp"] + a["fp"]) if a["tp"] + a["fp"] else None
        r = a["tp"] / (a["tp"] + a["fn"]) if a["tp"] + a["fn"] else None
        a["precision"] = round(p, 3) if p is not None else None
        a["recall"] = round(r, 3) if r is not None else None
        a["f1"] = round(2 * p * r / (p + r), 3) if p and r else 0.0
    return {"labelled_edge_snapshots": labelled_total, "by_strategy": agg}


# ================================================================== C. evacuation choice
geo = json.loads((ROOT / "data" / "geocode-cache.json").read_text(encoding="utf-8"))
ORIGINS = {"Bonsall": "Bonsall, California, USA", "Fallbrook": "Fallbrook, California, USA"}
SHELTERS = {"Oceanside High School": "Oceanside High School, Oceanside, California, USA",
            "Palomar College": "Palomar College, San Marcos, California, USA",
            "Fallbrook High School": "Fallbrook High School, Fallbrook, California, USA",
            "Pala Casino": "Pala Casino, Pala, California, USA"}
node = {k: ox.distance.nearest_nodes(G, geo[q]["lon"], geo[q]["lat"]) for k, q in {**ORIGINS, **SHELTERS}.items()}


def shelter_state(rows, name, t):
    """Latest status <= t; Full expires to unknown after FULL_TTL."""
    d = rows[(rows.n == norm_shelter(name)) & (rows.ts <= t)].sort_values("ts")
    if d.empty:
        return "Unknown"
    last = d.iloc[-1]
    if last.status == "Full" and t - last.ts > FULL_TTL:
        return "Unknown"
    if d[d.ts == last.ts].status.nunique() > 1:   # same-time disagreement
        return "Uncertain"
    return last.status


g_sh = gold[gold.category == "shelter"].assign(n=lambda d: d.entity.map(norm_shelter),
                                               ts=lambda d: [r.t0 if r.time_precision == "minute" else r.t1
                                                             for r in d.itertuples()])
s_sh = shel_rep[shel_rep.status.isin(["Open", "Closed", "Full"])]


def weighted(blocked, pen):
    H = G.copy()
    H.remove_edges_from([e for e in blocked if H.has_edge(*e)])
    for e in pen:
        if H.has_edge(*e):
            H.edges[e]["length"] *= PENALTY
    return H


def evacuation(snaps):
    out = {s: {"decisions": 0, "no_route": 0, "unavailable_shelter": 0, "crosses_closure": 0,
               "good": 0} for s in STRATS}
    detail = {}
    for snap in snaps:
        t = epoch(snap)
        gst = resolve_states(gold_reports(True), t)
        g_closed = {e for e, (s, _) in gst.items() if s == "Closed"}
        detail[snap] = {}
        for s in STRATS:
            blocked, pen = belief(t, s)
            H = weighted(blocked, pen)
            if s == "S4-KG":
                cands = [k for k in SHELTERS if kg_shelter_ok(k, t)]
            elif s == "S4":
                cands = [k for k in SHELTERS if shelter_state(s_sh, k, t) not in ("Closed", "Full")]
            elif s == "S2+sh":   # latest report wins, Full = Closed forever, no TTL
                cands = [k for k in SHELTERS
                         if s_sh[(s_sh.n == norm_shelter(k)) & (s_sh.ts <= t)].sort_values("ts").status.tail(1)
                         .isin(["Closed", "Full"]).sum() == 0]
            else:
                cands = list(SHELTERS)
            for o in ORIGINS:
                best = None
                for k in cands:
                    try:
                        L, p = nx.single_source_dijkstra(H, node[o], node[k], weight="length")
                        if best is None or L < best[0]:
                            best = (L, k, p)
                    except nx.NetworkXNoPath:
                        pass
                rec = out[s]
                rec["decisions"] += 1
                if best is None:
                    rec["no_route"] += 1
                    detail[snap][f"{s}:{o}"] = None
                    continue
                L, k, p = best
                pairs = set(zip(p, p[1:]))
                crosses = any((e[0], e[1]) in pairs for e in g_closed)
                unavailable = shelter_state(g_sh, k, t) in ("Closed", "Full")
                rec["crosses_closure"] += crosses
                rec["unavailable_shelter"] += unavailable
                rec["good"] += not (crosses or unavailable)
                km = sum(min(d["length"] for d in G.get_edge_data(x, y).values()) for x, y in zip(p, p[1:])) / 1000
                detail[snap][f"{s}:{o}"] = {"shelter": k, "km": round(km, 1), "crosses_closure": crosses,
                                             "shelter_unavailable": unavailable}
    return out, detail


evac, evac_detail = evacuation(SNAPS)
summary = {
    "reference_labels_scored": int(len(gold)),
    "fact_recall": fact_recall,
    "reference_road_labels_located": g_road.how.value_counts().to_dict(),
    "system_road_reports_located": s_road.how.value_counts().to_dict(),
    "edges_hour_level": edge_scores(SNAPS, True),
    "edges_day_level": edge_scores(DAY_SNAPS, False),
    "evacuation_hour_level": evac,
    "evacuation_detail": evac_detail,
    "notes": ["Reference = 48 AI-prefilled labels, policy approved by the author; no second annotator yet.",
              "Unlabelled edges are unknown and not scored.",
              "Great Oak High School not yet in the routing map."],
}
(OUT / "score-summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps({k: v for k, v in summary.items() if k != "evacuation_detail"}, indent=1, default=str))
