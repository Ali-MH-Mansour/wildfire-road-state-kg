"""The revised method (rules in em-rules-3.ttl), 23 Dec 2026.
  revised.py score <event>   set-based evaluation in Python, hour by hour, with ablations -> revised-<event>.json
  revised.py kg <event>      the same rules as SHACL on the RDF graph, validated and compared with Python -> revised-kg-<event>.json
  revised.py route           route and shelter choice on the Lilac Fire -> revised-route.json
Reader, location step and scope tests come from improve.py. <event>: lilac | saddleridge | cranston"""
import functools, json, re, sys, tempfile, time
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd
import improve as M, pipeline as P, pipeline3 as P3, carriageway
DAY = 86400; RANK = {"hedged": 0, "lift-inferred": 1, "inferred": 1, "stated": 2}
DC = {"NORTHBOUND": "NB", "SOUTHBOUND": "SB", "EASTBOUND": "EB", "WESTBOUND": "WB"}
def network(ev):
    if ev == "lilac":
        sys.path.insert(0, str(P.CODE)); import lilac_rules as R; carriageway.install(R)
    else: R = carriageway.install(P.rules(ev)) if ev == "saddleridge" else P3.rules()
    R.ref_locate = functools.lru_cache(None)(R.locate); R.new_locate = functools.lru_cache(None)(M.beyond(R)); R.heads = M.heads(R); return R
def rows(R, ev, version="v3", G=True, L=True, Pr=True):
    """one dict per report; lifts carry their scope"""
    loc = R.new_locate if G else R.ref_locate; s = R.s
    d = pd.read_csv(f"reports-{ev}-{version}.csv"); d = d[(d.kind == "road") & (d.status != "Mixed")]; out = []
    for i, r in d.iterrows():
        day = r["source_type"] == "News" and Pr; b = {"id": f"r{i}", "s": int(r["ts"]) - DAY if day else int(r["ts"]), "a": int(r["ts"]), "text": r["text"], "cause": r["cause"], "certainty": r["certainty"]}
        dr = DC.get(str(r["direction"]).upper(), str(r["direction"]).upper()); dr = dr if dr in ("NB", "SB", "EB", "WB") else None
        if r["status"] == "AreaLift":
            k = "lift"
            if L and M.PROMISED.search(r["text"]): k = "planned"
            out.append({**b, "kind": k, "own": not (L and M.foreign(r["text"], ev.capitalize())), "road": None, "dir": None}); continue
        e, how = loc(s(r["road"]), s(r["from"]), s(r["to"]), s(r["at"]), s(r["direction"])); named = r.get("named_section") in (True, "True")
        out.append({**b, "kind": "road", "road": s(r["road"]), "dir": dr, "edges": e, "how": how, "status": r["status"]})
        if L and r["status"] == "Open" and how == "none" and not named and s(r["road"]) in R.road_edges: out.append({**b, "id": b["id"] + "L", "kind": "lift", "own": True, "road": r["road"], "dir": dr})
    return out
def later(ns, n, os_, o): return (n > o and (ns > o or os_ < o)) or (ns == n and os_ < o and n >= os_)
def evaluate(R, rw, places=None):
    """place -> [(status, rank, derived?, from, until)]; the three strata applied to sets"""
    O = defaultdict(list); Ls = [r for r in rw if r["kind"] == "lift" and r["own"]]
    for r in rw:
        if r["kind"] == "road":
            for e in r["edges"]: O[e].append(r)
    out = {}
    for e, v in O.items():
        obs = []
        for o in v:
            end = [n["a"] for n in v if n is not o and RANK[n["certainty"]] >= RANK[o["certainty"]] and later(n["s"], n["a"], o["s"], o["a"])]
            if o["status"] in ("Closed", "PartialClosure", "Uncertain") and o["cause"] in ("fire", "unknown"):
                for l in Ls:
                    if later(l["s"], l["a"], o["s"], o["a"]) and (l["road"] is None or e in R.heads(l["road"], l["dir"])):
                        end.append(l["a"])
                        u = [n["a"] for n in v if RANK[n["certainty"]] >= 1 and later(n["s"], n["a"], l["s"], l["a"])]
                        obs.append(("Open", 1, 1, l["a"], min(u, default=9e12)))
            obs.append((o["status"], RANK[o["certainty"]], 0, o["a"], min(end, default=9e12)))
        out[e] = obs
    return out
def at(ev_, t):
    S = {}
    for e, obs in ev_.items():
        z = [(1 - d, r, a, s) for s, r, d, a, u in obs if a <= t < u]
        if z: m = max(x[:3] for x in z); q = {x[3] for x in z if x[:3] == m}; S[e] = q.pop() if len(q) == 1 else "Uncertain"
    return S
def reference(ev, R):
    g = {"__name__": "x", "__file__": "score.py"}; src = Path("score.py").read_text(encoding="utf-8"); exec(compile(src[:src.index("edge = {}; stretch = {}")], "score", "exec"), g); U = g["U"]
    if ev == "lilac":
        ST = sorted({frozenset(x["edges"]) for x in g["gold"] if x["edges"]}, key=sorted); T = {}
        for t in g["HOURS"]:
            for i, k in enumerate(ST):
                l = [g["G_AT"][t][e][0] for e in k if e in g["G_AT"][t]]; T[f"L{i}", t] = "Closed" in l if l else None
        return g["HOURS"], [(f"L{i}", k) for i, k in enumerate(ST)], T, g
    ref = pd.read_csv(f"reference-{ev}.csv"); a, b = ("2019-10-11T05:00", "2019-10-12T18:00") if ev == "saddleridge" else ("2018-07-25T18:00", "2018-07-30T01:00"); H = list(range(U(a), U(b) + 1, 3600)); T = {}; seg = []
    for r in ref.itertuples():
        seg.append((r.id, frozenset(R.ref_locate(r.road, r[4], r.to, None, r.direction)[0])))
        o, c, d, e = (U(x) if isinstance(x, str) else None for x in (r.open_until, r.closed_from, r.closed_until, r.open_from))
        for t in H: T[r.id, t] = False if t <= o else True if c <= t <= d else False if e and t >= e else None
    return H, seg, T, g
def score(ev):
    R = network(ev); H, seg, T, g = reference(ev, R); res = {}
    conf = {"revised": {}, "- reading": {"version": "v2"}, "- location": {"G": False}, "- lift scope": {"L": False}, "- time precision": {"Pr": False}, "old rules, new reading": {"G": False, "L": False, "Pr": False}, "v2": {"version": "v2", "G": False, "L": False, "Pr": False}}
    fs = {}
    for n, k in conf.items():
        E = evaluate(R, rows(R, ev, **k)); fs[n] = lambda t, E=E: {e for e, s in at(E, t).items() if s == "Closed"}
    X = rows(R, ev)
    def latest(t, dirs):
        S = {}
        for r in sorted((r for r in X if r["kind"] == "road" and r["a"] <= t), key=lambda r: r["a"]):
            for e in r["edges"] if dirs else r["any"]: S[e] = "Closed" if r["raw"] == "Closed" else r["raw"]
        return {e for e, s in S.items() if s == "Closed"}
    d = pd.read_csv(f"reports-{ev}-v3.csv")
    for r in X:
        if r["kind"] == "road": q = d.loc[int(r["id"][1:])]; r["raw"] = "Uncertain" if r["certainty"] == "hedged" else q["raw_status"]; r["any"] = R.new_locate(*(R.s(q[c]) for c in ("road", "from", "to", "at")), None)[0]
    fs["latest, new reading"] = lambda t: latest(t, False); fs["latest + direction, new reading"] = lambda t: latest(t, True)
    fs["whole road, new reading"] = lambda t: set().union(*[R.road_edges.get(r["road"], set()) for r in X if r["kind"] == "road" and r["a"] <= t and r["raw"] == "Closed"], set())
    for n, f in fs.items():
        a = dict(tp=0, fp=0, fn=0, tn=0); tl = {i: "" for i, _ in seg}
        for t in H:
            bl = f(t)
            for i, k in seg:
                w = T[i, t]; p = bool(k & bl); tl[i] += "." if w is None else "oxmC"[2 * w + p]
                if w is not None: a["tp" if w and p else "fn" if w else "fp" if p else "tn"] += 1
        res[n] = {**g["metrics"](a), "timeline": tl}; print(ev, n.ljust(32), a, res[n]["balanced_accuracy"], res[n]["mcc"], flush=True)
    x = [r for r in X if r["kind"] == "road"]
    json.dump({"reports": len(x), "located": Counter(r["how"] for r in x), "lifts_area": sum(r["kind"] == "lift" and r["road"] is None for r in X), "lifts_foreign": sum(r["kind"] == "lift" and not r["own"] for r in X), "lifts_road": sum(r["kind"] == "lift" and r["road"] is not None for r in X), "planned": sum(r["kind"] == "planned" for r in X), "results": res}, open(f"revised-{ev}.json", "w"), indent=1)
def kg(ev):
    R = network(ev); sys.modules["lilac_rules"] = R; sys.path.insert(0, str(P.CODE)); import lilac_kg as K
    from rdflib import RDF, Graph, Literal
    EM, EX = K.EM, K.EX; K.OUT = Path(tempfile.mkdtemp()); K.RULES = Graph().parse("em-rules-3.ttl"); K.road_edges = R.road_edges; rw = rows(R, ev); k = K.KG(ev); g = k.g; g += K.RULES
    g.add((K.AREA, EM.affectedBy, K.FIRE)); seg = {}; other = EX.OtherFire; g.add((other, RDF.type, EM.Wildfire)); roads = {r["road"] for r in rw if r["kind"] == "lift" and r["road"]}
    def times(n, r): g.add((n, EM.intervalStart, Literal(r["s"])))
    for r in rw:
        rep = EX[f"{ev}_{r['id']}"]
        if r["kind"] == "planned": g.add((rep, RDF.type, EM.PlannedLiftReport)); continue
        if r["kind"] == "lift":
            g.add((rep, RDF.type, EM.AreaLiftReport)); g.add((rep, EM.liftsClosuresOf, K.FIRE if r["own"] else other)); g.add((rep, EM.liftArea, K.AREA)); g.add((rep, EM.t, Literal(r["a"]))); g.add((rep, EM.intervalEnd, Literal(r["a"]))); times(rep, r)
            if r["road"]: g.add((rep, EM.liftRoad, k._road(r["road"])))
            if r["dir"]: g.add((rep, EM.liftDirection, EM[r["dir"]]))
            continue
        for e in r["edges"]:
            n = K.seg_iri(e); seg[n] = e
            for q in roads:
                if e in R.road_edges[q]:
                    g.add((n, EM.partOfRoad, K.road_iri(q)))
                    for d in ("NB", "SB", "EB", "WB"):
                        if e in R.heads(q, d): g.add((n, EM.leadsTo, EM[d]))
        k.add({"id": r["id"], "kind": "road", "place": r["road"], "edges": r["edges"], "status": r["status"], "certainty": r["certainty"], "cause": r["cause"], "direction": r["dir"], "t": r["a"], "end": r["a"]})
        for o in g.objects(rep, EM.hasObservation): times(o, r)
    if ev == "lilac":     # shelter reports as before, with the same definition of "later"
        d = pd.read_csv("reports-lilac-v2.csv")
        for i, r in d[d.kind == "shelter"].iterrows():
            k.add({"id": f"s{i}", "kind": "shelter", "place": r["shelter"], "edges": set(), "status": r["status"], "certainty": "stated", "cause": r.get("cause"), "t": int(r["ts"]), "end": int(r["ts"])})
            for o in g.objects(EX[f"{ev}_s{i}"], EM.hasObservation): g.add((o, EM.intervalStart, Literal(int(r["ts"]) - (DAY if r["source_type"] == "News" else 0))))
    k.run_rules(); g = k.g; print(ev, k.n_obs, len(g), k.rule_seconds, flush=True)
    U = lambda s: K.epoch(s); H = {"lilac": range(U("2017-12-07T21:00"), U("2017-12-11T18:00") + 1, 10800), "saddleridge": range(U("2019-10-11T05:00"), U("2019-10-12T18:00") + 1, 10800), "cranston": range(U("2018-07-25T18:00"), U("2018-07-30T01:00") + 1, 10800)}[ev]
    E = evaluate(R, rw); valid = defaultdict(list); same = diff = 0; ex = []
    for o, p in g.subject_objects(EM.about):          # read the derived intervals back
        if p in seg: valid[seg[p]].append((str(g.value(o, EM.status)).split("#")[1], int(g.value(g.value(o, EM.certainty), EM["rank"])), int((o, EM.derivedFrom, None) in g), int(g.value(o, EM.intervalEnd)), int(g.value(o, EM.validUntil) or 9e12)))
    for t in H:
        a, b = at(valid, t), at(E, t)
        for e in set(a) | set(b):
            if a.get(e) == b.get(e): same += 1
            else: diff += 1; ex.append([t, str(e), a.get(e), b.get(e)])
    # the SPARQL state query of code/lilac_kg.py at the last moment
    q = {seg[p]: v[0] for p, v in k.states(H[-1], "em:RoadSegment").items() if p in seg}; z = at(E, H[-1]); sq = sum(q.get(e) == z.get(e) for e in set(q) | set(z)), len(set(q) | set(z))
    sh = {}
    if ev == "lilac": sh = {t: {n: v[0] for n, v in k.shelter_states(t).items()} for t in H}
    out = {"observations": k.n_obs, "skipped": k.skipped, "triples": len(g), "rule_seconds": k.rule_seconds, "supersedes": len(set(g.triples((None, EM.directlySupersedes, None)))), "validUntil": len(set(g.triples((None, EM.validUntil, None)))),
        "lift_derived": len(set(g.subjects(EM.certainty, EM.LiftInferred))), "moments": len(H), "agree": same, "differ": diff, "examples": ex[:5], "state_query_last_moment": sq, "shelters": sh}
    json.dump(out, open(f"revised-kg-{ev}.json", "w"), indent=1); print({x: y for x, y in out.items() if x != "shelters"}, flush=True)
    out["violations"] = k.validate(); json.dump(out, open(f"revised-kg-{ev}.json", "w"), indent=1); print(out["violations"], flush=True)
def route():
    src = Path("score.py").read_text(encoding="utf-8"); g = {"__name__": "x", "__file__": "score.py"}; exec(compile(src[:src.index("CONF = [")], "score", "exec"), g)
    R = network("lilac"); rw = rows(R, "lilac"); E = evaluate(R, rw); ns = g["ns"]; ORI, RT, plans = g["ORI"], g["RT"], g["plans"]; lifts = [r for r in rw if r["kind"] == "lift" and r["own"]]
    d = pd.read_csv("reports-lilac-v2.csv"); d = d[(d.kind == "shelter") & d.status.isin(["Open", "Closed", "Full"])]; SR = defaultdict(list)
    for _, r in d.iterrows(): SR[ns["norm_shelter"](r["shelter"])].append((r["status"], int(r["ts"]) - (DAY if r["source_type"] == "News" else 0), int(r["ts"])))
    def shelter(k, t):                       # the same strata for shelters; "full" ends after 24 h
        v = SR[ns["norm_shelter"](k)]; z = [(n, s) for s, m, n in v if n <= t < min([b for x in v for a, b in [x[1:]] if later(a, b, m, n)] + ([n + DAY] if s == "Full" else []), default=9e12)]
        q = {s for n, s in z if n == max(z)[0]}; return q.pop() if len(q) == 1 else "Uncertain" if q else "Unknown"
    def bel(t):
        S = at(E, t); pen = {e for e, s in S.items() if s in ("PartialClosure", "Uncertain")}; last = {}
        for r in sorted((r for r in rw if r["kind"] == "road" and r["a"] <= t and r["how"] in ("none", "unresolved") and r["road"] in R.road_edges), key=lambda r: r["a"]): last[r["road"]] = r
        for q, r in last.items():
            if r["status"] != "Open" and not any(l["a"] <= t and l["a"] > r["a"] and l["road"] in (None, q) for l in lifts): pen |= R.road_edges[q] - set(S)
        return {e for e, s in S.items() if s == "Closed"}, pen
    def simple(t):
        S = {}; last = {}
        for r in sorted((r for r in rw if r["kind"] == "road" and r["a"] <= t), key=lambda r: r["a"]):
            if r["edges"]:
                for e in r["edges"]: S[e] = r["status"]
            elif r["road"] in R.road_edges: last[r["road"]] = r
        pen = {e for e, x in S.items() if x in ("PartialClosure", "Uncertain")}
        for q, r in last.items():
            if r["status"] != "Open": pen |= R.road_edges[q] - set(S)
        return {e for e, x in S.items() if x == "Closed"}, pen
    out = {}; T = {}; agree = Counter()
    for t in RT:
        bl = {e for e, x in g["G_AT"][t].items() if x[0] == "Closed"}; ok = [k for k in ns["SHELTERS"] if ns["shelter_state"](ns["g_sh"], k, t) not in ("Closed", "Full")]; D, s_, p = plans(bl, set(), ok); T[t] = (bl, ok, {o: sum(D[a][b]["l"] for a, b in zip(p[o], p[o][1:])) for o in ORI if o in p}, bel(t))
        for k in ns["SHELTERS"]: agree[k, ns["shelter_state"](ns["g_sh"], k, t), shelter(k, t)] += 1
    old = lambda t: g["B"]["S4", "v2", t] if ("S4", "v2", t) in g["B"] else g["belief"](g["RL"], g["LIL"]["v2"], t, "S4")
    for name, b, sh in (("check: first version, reference shelters", old, "ref"), ("revised, reference shelters", lambda t: T[t][3], "ref"), ("revised, shelters from reports as before", lambda t: T[t][3], "old"), ("revised, shelters by the revised rules", lambda t: T[t][3], "new"), ("simple rule, revised reading, reference shelters", simple, "ref"), ("simple rule, revised reading, shelters from reports", simple, "old"),
        ("revised without closures that have no reference label, reference shelters", lambda t: (T[t][3][0] & set(g["G_AT"][t]), T[t][3][1]), "ref")):
        c = Counter(); ex = []; by = Counter()
        for t in RT:
            bl, pen = b(t); gbl, ok, best, _ = T[t]; cand = ok if sh == "ref" else g["shelters_ok"]("v2", t, g["SH"]["v2"]) if sh == "old" else [k for k in ns["SHELTERS"] if shelter(k, t) not in ("Closed", "Full")]
            D, s_, p = plans(bl, pen, cand)
            for o in ORI:
                c["n"] += 1
                if o not in p: c["no_route"] += 1; continue
                q = p[o]; cr = any((y, x, D[x][y]["key"]) in gbl for x, y in zip(q, q[1:])); un = s_[q[0]] not in ok; c["crosses"] += cr; c["shelter"] += un; c["good"] += not (cr or un)
                if un: by[s_[q[0]]] += 1
                if not (cr or un) and o in best: ex.append(sum(D[x][y]["l"] for x, y in zip(q, q[1:])) - best[o])
        out[name] = {**c, "share": {k: round(100 * c[k] / c["n"], 1) for k in ("no_route", "crosses", "shelter", "good")}, "extra_km": round(sum(ex) / len(ex) / 1000, 2), "wrong_shelters": by}; print(name, out[name], flush=True)
    out["shelter_states (name, reference, revised): moments"] = {" | ".join(k): v for k, v in agree.items()}; print(out["shelter_states (name, reference, revised): moments"]); json.dump(out, open("revised-route.json", "w"), indent=1)
def engine(_=None):
    """general SHACL engine against set queries on the reference graph of the Lilac Fire, revised rules"""
    s = Path("kg_check.py").read_text(encoding="utf-8"); g = {"__name__": "x", "__file__": "kg_check.py"}; exec(compile(s[:s.index('for name in ("reference", "system"):')], "kg", "exec"), g); K = g["K"]
    from rdflib import Graph, Literal
    K.RULES = Graph().parse("em-rules-3.ttl"); first = K.KG
    class KG3(first):
        def run_rules(self, engine="sparql"):
            self.g += K.RULES; self.g.add((K.AREA, K.EM.affectedBy, K.FIRE))
            for p in (K.EM.RoadObservation, K.EM.ShelterObservation, K.EM.AreaLiftReport):
                for o in list(self.g.subjects(K.RDF.type, p)): self.g.add((o, K.EM.intervalStart, Literal(int(self.g.value(o, K.EM.t)))))
            return super().run_rules(engine)
    K.KG = KG3; r = K.check_engines(g["rows"]("reference")); json.dump(r, open("revised-engine.json", "w"), indent=1); print(r)
if __name__ == "__main__": {"engine": engine, "score": score, "kg": kg, "route": lambda *_: route()}[sys.argv[1]](*sys.argv[2:])
