"""Improved reading and rules (exploratory, 23 Dec 2026). Uses pipeline.py / pipeline3.py unchanged; writes improve-<event>.json; the event is the argument.
Every change has its own switch:
 R  reading: one sentence gives one statement per road (lists, "A and B", status headers); ramps, connectors, truck lanes,
    promises ("will be lifted", "expected to reopen") and areas ("south of the 118") are not statements about the road;
 L  scoped lift: "SB 5 is open" ends the earlier closures of that road and direction; an area lift counts only for its own
    fire and only if it is a fact and not a promise;
 P  time precision: an item dated only by its day cannot replace or lift a statement whose hour is known and lies in that day.
The defects were seen on all three events, so none of them is an independent test of these changes."""
import builtins, functools, json, re, sys
from pathlib import Path
import pandas as pd, networkx as nx
import pipeline as P, pipeline3 as P3, carriageway
DAY = 86400
re._MAXCACHE = 100000        # the street gazetteer has more patterns than Python keeps by default
class Stop(Exception): pass
NUM = {"lilac": {"76": "CA 76", "15": "I-15", "395": "Old Highway 395"}, "saddleridge": {"5": "I-5", "14": "CA 14", "118": "CA 118", "210": "I-210", "405": "I-405"},
       "cranston": {"74": "CA 74", "243": "CA 243", "371": "CA 371"}}
def reader(event, resolve):
    n = NUM[event]; N = "|".join(sorted(n, key=len, reverse=True)); I = re.I
    D = r"(?:north|south|east|west)bound|[nsew]b|both directions"
    PRE = r"(?:old\s+|the\s+|#|state\s+|sr|ca|i|us|interstates?|highways?|hwys?\.?|routes?|rte|fwy|freeway)"
    RT = rf"(?:{PRE}[\s\-.#]*)*\(?(?:{N})(?!\d|[,:.]\d|%|\s?(?:acres|a\.?m|p\.?m|%|percent|minutes|miles|people|homes|structures|degrees|hours|days))\)?(?:\s?(?:fwys?|freeways?)\b)?"
    ONE = rf"(?:(?:{D})(?:\s*(?:/|&|and)\s*(?:{D}))?\s+(?:lanes\s+(?:of|on)\s+)?)?{RT}(?:\s*(?:{D}|n/s|e/w|[nsew])\b(?:\s*(?:/|&|and)\s*(?:{D})\b)?)?"
    GROUP = re.compile(rf"(?<![\w$.:/@])(?<!\d-)(?<!\d,)(?<!\d, )(?:{ONE})(?:\s*(?:,|/|&|and|,\s*and)\s*(?:{ONE}))*", I)
    ST = r"re-?opened|re-?opens?|opened|open|closed|closures?|closes|closing|shut\s?down|shut|blocked"
    S = re.compile(rf"\b(?:{ST})\b", I); isopen = lambda w: "open" in w.lower()
    FILL = r"(?:\s*[:,\-–>]*\s*(?:is|are|was|were|has|have|had|been|be|being|now|also|just|still|remains?|remained|will|completely|fully|again|btw|lanes?|all|both ways|in|both directions|due|to|the|road|fire|#\w+)\b)*\s*:?\s*"
    END = rf"(?=\s*(?:[.,;:()!\n•…]|$|(?:{PRE}[\s\-.#]*)+(?:{N})\b|\b(?:near|due|because|while|as well|and|&|is|are|was|were|remains?|has|also|{ST}|{D})\b))"
    PAIR = re.compile(rf"\s*at\s+(?P<a>{RT}|[^\d.,;:]{{2,25}}?)\s+(?:to|and|&)\s+(?P<b>{RT}|[^\d.,;:]{{2,30}}?){END}", I)
    LOC = re.compile(rf"\s*(?:(?:from|between|btwn?|b/[wn])\s+(?P<a>.{{2,45}}?)\s*(?:\bto\b|\band\b|&|-|–)\s*(?P<b>{RT}|.{{2,40}}?){END}|(?:at|@|near|from|starting|(?:just\s+)?(?:north|south|east|west)\s+of)\s+(?P<c>{RT}|.{{2,30}}?)(?=\s*(?:[.,;:()!\n•…]|$|\b(?:due|because|while|and|&|is|are|was|in|to|coming|for|{ST}|{D})\b))|(?P<d>{N})\s*-\s*(?P<e>[A-Z]\w+))", I)
    SKIP = re.compile(r"^\W*(?:truck|ramps?|off-?ramps?|on-?ramps?|connectors?|exit|interchange|to\s+(?:[nsew]b|the)\b[^.;]{0,25}connector|and\s+\w+\s+intersection)", I)
    PROMISE = re.compile(r"\b(?:will|would|to be|expected|set to|should|may|might|could|if|plan(?:s|ned)? to|begin|when|until|hopes?)\b[^.;]{0,30}$", I)
    AREA = re.compile(r"\b(?:north|south|east|west|vicinity|areas?|side)\s+of\s+$|\b(?:take|use|via|try|toward|towards|instead of|took)\s+(?:the\s+)?$", I)
    CLAUSE = re.compile(r"(?<!\bSt)(?<!\bRd)(?<!\bHwy)(?<!\bAve)(?<!\bBl)(?<!\bDr)(?<!\bMt)[.;!?](?=\s|$)|\n|•|\bwhile\b|https?://\S+|…", I)
    CONN = re.compile(r"\bconnectors?\s*:|truck\s+(?:routes?|lanes?)", I)
    code = {"north": "NB", "south": "SB", "east": "EB", "west": "WB", "n": "NB", "s": "SB", "e": "EB", "w": "WB"}
    def place(x):
        x = x.strip(" ,."); m = re.fullmatch(RT, x, I)
        return n[re.search(rf"(?:{N})", x)[0]] if m else resolve(x) or resolve("at " + x)
    def read(t):
        t = re.sub(r"\b(Rd|Ave|Blvd|Hwy|St|Dr|Ln|Pkwy|Bl|Rte|E|W|N|S|Mt)\.", r"\1", t.replace("&amp;", "&").replace("’", "'"), flags=I); t = CONN.split(t)[0] if re.search(r"connectors?\s*:", t, I) else t; out = []; head = None
        parts, p = [], 0
        for m in CLAUSE.finditer(t): parts.append(t[p:m.end()]); p = m.end()
        parts.append(t[p:])
        for c in parts:
            if not re.search(rf"\b(?:{N})\b", c):
                w = S.findall(c); head = (isopen(w[-1]) if w and re.search(r":\s*$|closures\b", c, I) else head); continue
            if c.rstrip().endswith("?"): continue
            i, items = 0, []
            while (g := GROUP.search(c, i)):
                i = g.end()
                if AREA.search(c[:g.start()]) or SKIP.search(c[g.end():]): continue
                f = re.match(rf"{FILL}(?:(?P<s>{ST})\b)?{FILL}", c[g.end():], I); after = c[g.end():][f.end():] if f else c[g.end():]
                two = [z for z in (PAIR.match(after), PAIR.match(c[g.end():])) if z and place(z["a"]) and place(z["b"])]
                l = LOC.match(after) or LOC.match(c[g.end():]); st = f and f["s"]; loc = (None, None, None)
                if two:
                    l = two[0]; i = c.index(l[0], g.end()) + len(l[0]); loc = (l["a"], l["b"], None)
                elif l:
                    i = g.end() + (f.end() if LOC.match(after) else 0) + l.end()
                    loc = (l["a"] or l["d"], l["b"] or l["e"], l["c"])
                items.append((g, st, loc, bool(l)))
                if l and not st:
                    k = re.match(rf"{FILL}(?P<s>{ST})\b", c[i:], I)
                    if k: items[-1] = (g, k["s"], loc, True); i += k.end()
            for j, (g, st, loc, has) in enumerate(items):
                before = c[:g.start()]
                if st: o = isopen(st); pos = g.end()
                else:
                    w = list(S.finditer(before))
                    if w: o = isopen(w[-1][0]); pos = w[-1].start()
                    elif j == 0 and len(items) == 1 and (w := S.search(c, g.end())) and w.start() - g.end() < 45: o = isopen(w[0]); pos = w.start()
                    elif head is not None: o = head; pos = None
                    elif (w := [x[1] for x in items[j + 1:] if x[1]]): o = isopen(w[0]); pos = g.end()
                    else: continue
                if o and (PROMISE.search(c[:pos] if pos is not None else "") or re.match(r"[^.;:]{0,30}\b(?:to be|expected|will|would|may|could)\b", c[g.end():], I) or re.search(r"partial|evacuat|escort|expected|two lanes|portion|parts? of|some ", c, I) and not has): continue
                if not o and re.search(r"\b(?:earlier|had been|were closed and reopened|previously|before)\b", c, I): continue
                a, b, at = (place(x) if x else None for x in loc)
                for u in re.finditer(ONE, g[0], I):
                    num = re.search(rf"(?<!\d)(?:{N})(?!\d)", u[0]); s = u[0].lower()
                    ds = [code[x] for x in re.findall(r"\b(north|south|east|west)bound", s)] + [code[x] for x in re.findall(r"\b([nsew])b\b", s)]
                    if re.search(r"\d\s*(?:n/s|e/w)\b", s): ds = []
                    elif not ds and (z := re.search(r"(?:\d|fwy|freeway)\s*([nsew])$", s)): ds = [code[z[1]]]
                    r = n[num[0]]; ds = list(dict.fromkeys(ds)); ds = [None] if len(ds) != 1 else ds
                    q = lambda x: None if x == r else x
                    out.append({"road": r, "direction": ds[0], "from": q(a), "to": q(b), "at": q(at), "status": "Open" if o else "Closed", "named_section": has, "clause": c})
        return out
    return read
def extract(event):
    """v2 reports, plus the statements of the new reader for the same sentences (columns as in v2)"""
    box = {}; real = builtins.compile
    def hook(src, name, mode, *a, **k):
        if name == "lilac_extract": src = src.replace("rep = pd.DataFrame(reports)", "BOX['ns'] = globals()\nraise BOX['stop']").replace("for _, r in stream.iterrows():", "for _, r in []:").replace("import gzip", "import gzip, sys\nBOX = sys.modules['improve_box'].BOX", 1)
        return real(src, name, mode, *a, **k)
    import types; m = types.ModuleType("improve_box"); m.BOX = box; box["stop"] = Stop(); sys.modules["improve_box"] = m; builtins.compile = hook
    try: P3.extract("v2") if event == "cranston" else P.extract(event, "v2")
    except Stop: pass                     # only its vocabulary is needed; its v2 reports are on disk
    finally: builtins.compile = real
    rep = pd.read_csv(f"reports-{event}-v2.csv"); ns = box["ns"]; read = reader(event, ns["resolve"]); rows = []
    for _, r in ns["stream"].iterrows():
        t = r["factText"]
        if ns["AREA_LIFT"].search(t): continue
        ts = int(r["unixTimestamp"]); ts = ((ts + 3600) // DAY + 1) * DAY if r["source_type"] == "News" else ts
        hedge = bool(ns["HEDGE"].search(t)); lanes = lambda c: ns["LANES"].search(c) and not re.search(r"all lanes|both directions", c, re.I)
        for s in {json.dumps(x): x for x in read(t)}.values():
            st = "Uncertain" if hedge else "PartialClosure" if lanes(s["clause"]) and s["status"] == "Closed" else s["status"]
            rows.append({**s, "ts": ts, "source_type": r["source_type"], "text": t, "kind": "road", "raw_status": s["status"], "status": st, "certainty": "hedged" if hedge else "stated",
                         "cause": "other" if ns["CAUSE_OTHER"].search(t) else "fire" if ns["CAUSE_FIRE"].search(t) else "unknown"})
    new = pd.DataFrame(rows); lifts = rep[rep.status == "AreaLift"]
    streets = rep[(rep.kind == "road") & rep.road.notna() & ~rep.road.isin(list(NUM[event].values()) + ["ALL"])]     # named streets: read as before
    return rep, pd.concat([new, lifts, streets]).sort_values("ts", kind="stable").reset_index(drop=True)
def beyond(R):
    """G: "SB 5 closed at X" also covers the edge that leads on from X in that direction. The published step keeps only edges with
    both ends within 1 km of X, and freeway edges are often longer. Reports without a direction are placed as before."""
    base = R.locate; ax = {"NB": ("y", 1), "SB": ("y", -1), "EB": ("x", 1), "WB": ("x", -1)}; N = R.G.nodes; near = {}
    def loc(road, frm, to, at, direction):
        e, how = base(road, frm, to, at, direction); d = R.DIR_MAP.get(str(direction).upper(), str(direction).upper())
        if d not in ax or not R.s(at) or (R.s(frm) and R.s(to)) or road not in R.road_edges: return e, how
        if (road, at) not in near:
            H = R.G.edge_subgraph(R.road_edges[road]).to_undirected(); near[road, at] = set()
            for x in R.junction(road, at): near[road, at] |= set(nx.single_source_dijkstra_path_length(H, x, cutoff=1000, weight="length"))
        a, s = ax[d]; e = e | {x for x in R.road_edges[road] if x[0] in near[road, at] and (N[x[1]][a] - N[x[0]][a]) * s > 0}
        return e, "at" if e else how
    return loc
def foreign(t, own): return bool(re.search(rf"\b(?!{own}\b|Cal\b|CAL\b)[A-Z]\w+ Fire\b", t))
PROMISED = re.compile(r"\b(?:would|will|to) be (?:lifted|re-?opened)|\bbegin lifting|exception of", re.I)
def heads(R):
    """edges of a road that lead in a direction, judged over 2 km and not on one edge"""
    memo = {}; ax = {"NB": ("y", 1), "SB": ("y", -1), "EB": ("x", 1), "WB": ("x", -1)}
    def f(road, d):
        if (road, d) not in memo:
            E = R.road_edges.get(road, set())
            if d not in ax: memo[road, d] = set(E)
            else:
                H = R.G.edge_subgraph(E); N = R.G.nodes; a, s = ax[d]; out = set()
                for e in E:
                    L = nx.single_source_dijkstra_path_length(H, e[1], cutoff=2000, weight="length"); far = max(L, key=lambda x: abs(N[x]["x"] - N[e[0]]["x"]) + abs(N[x]["y"] - N[e[0]]["y"]))
                    if (N[far][a] - N[e[0]][a]) * s > 0: out.add(e)
                memo[road, d] = out
        return memo[road, d]
    return f
def states(R, H, rd, t, own, L=True, Pr=True, base_lift=True):
    """edge -> [status, certainty, cause, ts, hour known]"""
    rank = {"hedged": 0, "lift-inferred": 1, "inferred": 1}; S = {}
    x = rd[rd.ts <= t]
    for r in x.itertuples():
        exact = r.source_type != "News"; late = lambda q: Pr and not exact and q[4] and q[3] >= r.ts - DAY
        if r.status == "AreaLift":
            if not base_lift or L and (foreign(r.text, own) or PROMISED.search(r.text)): continue
            tgt = list(S)
        elif L and r.status == "Open" and r.how == "none" and not (r.named_section is True):
            tgt = [e for e in S if e in H(r.road, {"NORTHBOUND": "NB", "SOUTHBOUND": "SB", "EASTBOUND": "EB", "WESTBOUND": "WB"}.get(r.direction, r.direction))]
        else:
            for e in r.ed:
                q = S.get(e); n = [r.status, r.certainty, r.cause, r.ts, exact]
                if q:
                    if late(q): continue
                    if q[1] != "lift-inferred":
                        a, b = rank.get(r.certainty, 2), rank.get(q[1], 2)
                        if a < b: continue
                        if a == b and r.ts == q[3] and r.status != q[0]: n[0] = "Uncertain"
                S[e] = n
            continue
        for e in tgt:
            q = S[e]
            if q[0] in ("Closed", "PartialClosure", "Uncertain") and q[2] in ("fire", "unknown") and not late(q): S[e] = ["OpenInferred", "lift-inferred", q[2], r.ts, exact]
    return S
if __name__ == "__main__":
    src = Path("score.py").read_text(encoding="utf-8"); g = {"__name__": "x", "__file__": "score.py"}
    exec(compile(src[:src.index("edge = {}; stretch = {}")], "score", "exec"), g); U, metrics, located, belief = (g[k] for k in ("U", "metrics", "located", "belief"))
    for nme in ("names",): pass
    ST = {frozenset(x["edges"]) for x in g["gold"] if x["edges"]}; OUT = {}
    for ev in sys.argv[1:] or ("lilac", "saddleridge", "cranston"):
        R = g["RL"] if ev == "lilac" else carriageway.install(P.rules(ev)) if ev == "saddleridge" else P3.rules()
        R.locate = functools.lru_cache(None)(R.locate)
        old, new = extract(ev); new.to_csv(f"reports-{ev}-v3.csv", index=False); print("extracted", flush=True)
        D = {"v2": located(R, old), "v3": located(R, new)}; R.locate = beyond(R)
        D["v3G"] = located(R, new)
        R.locate = functools.lru_cache(None)(R.locate)
        for d in D.values():
            if "named_section" not in d: d["named_section"] = False
        if ev == "lilac":
            H_ = g["HOURS"]; seg = [(f"L{i}", k) for i, k in enumerate(sorted(ST, key=lambda k: sorted(k)))]
            def truth(k, t):
                l = [g["G_AT"][t][e][0] for e in k[1] if e in g["G_AT"][t]]; return ("Closed" in l) if l else None
        else:
            ref = pd.read_csv(f"reference-{ev}.csv"); a, b = ("2019-10-11T05:00", "2019-10-12T18:00") if ev == "saddleridge" else ("2018-07-25T18:00", "2018-07-30T01:00")
            H_ = list(range(U(a), U(b) + 1, 3600)); tm = {r.id: [U(x) if isinstance(x, str) else None for x in (r.open_until, r.closed_from, r.closed_until, r.open_from)] for r in ref.itertuples()}
            seg = [(r.id, R.locate(r.road, r[4], r.to, None, r.direction)[0]) for r in ref.itertuples()]
            def truth(k, t): a, b, c, d = tm[k[0]]; return False if t <= a else True if b <= t <= c else False if d and t >= d else None
            rd = pd.read_csv(f"reading-{ev}.csv"); rd["cause"] = "fire"; rd["raw_status"] = rd.status; rd["kind"] = "road"; rd["source_type"] = "Twitter"; rd["text"] = ""; rd["named_section"] = False; z = located(R, rd)
            if "extent" in z:
                for i, r in z.iterrows():
                    if r.extent == "whole": z.at[i, "ed"] = z.at[i, "ea"] = set(R.road_edges[r.road]); z.at[i, "how"] = "whole"
            z.loc[z.certainty == "hedged", "status"] = "Uncertain"; D["read"] = z
        print("located", flush=True); H = heads(R); W = {(k[0], t): truth(k, t) for k in seg for t in H_}; own = ev.capitalize(); res = {}
        A = {}; memo = {}
        for v in D:
            A[f"latest {v}"] = lambda t, v=v: belief(R, D[v], t, "S2")[0]; A[f"graph {v}"] = lambda t, v=v: {e for e, q in states(R, H, D[v], t, own, False, False).items() if q[0] == "Closed"}
            A[f"dirlatest {v}"] = lambda t, v=v: {e for e, q in states(R, H, D[v], t, own, False, False, False).items() if q[0] == "Closed"}
            for n_, l, p in (("+L", True, False), ("+P", False, True), ("+L+P", True, True)): A[f"graph {v} {n_}"] = lambda t, v=v, l=l, p=p: {e for e, q in states(R, H, D[v], t, own, l, p).items() if q[0] == "Closed"}
        for k_, f in A.items():
            a = dict(tp=0, fp=0, fn=0, tn=0); tl = {k[0]: "" for k in seg}
            for t in H_:
                key = (k_, int((D[k_.split()[1]].ts <= t).sum())); bl = memo[key] if key in memo else memo.setdefault(key, f(t))
                for k in seg:
                    w = W[k[0], t]; p = bool(k[1] & bl); tl[k[0]] += "." if w is None else "oxmC"[2 * w + p]
                    if w is not None: a["tp" if w and p else "fn" if w else "fp" if p else "tn"] += 1
            res[k_] = {**metrics(a), "timeline": tl}
            print(ev, k_.ljust(18), a, res[k_]["balanced_accuracy"], flush=True)
        OUT[ev] = {"located": {v: d.how.value_counts().to_dict() for v, d in D.items()}, "results": res}
        print(ev, OUT[ev]["located"]); [print(ev, i, l) for i, l in res["graph v3G +L+P"]["timeline"].items()]
    [json.dump(o, open(f"improve-{e}.json", "w"), indent=1) for e, o in OUT.items()]
