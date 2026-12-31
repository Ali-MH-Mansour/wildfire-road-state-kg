"""C4: location on divided roads. Replaces segment, junction and direction handling of
code/lilac_rules.py in memory. Found on the second event; leaves both-way roads as they were.
 - a segment is the directed path along the road from A to B and the one from B to A, so both
   carriageways of a freeway are covered (the published function follows only one of them);
 - a signed direction (NB, EB, ...) is matched to the net displacement of the path, or of the
   edge for a point location, not to the dominant compass axis of each edge;
 - a carriageway with no node within 400 m of the crossing road is entered at its closest
   approach, up to 1500 m."""
import numpy as np, networkx as nx, osmnx as ox
def install(R):
    G = R.G; AX = {"NB": ("y", 1), "SB": ("y", -1), "EB": ("x", 1), "WB": ("x", -1)}; jc = {}
    old = R.junction
    def dcode(d): 
        d = R.DIR_MAP.get(d.upper(), d.upper()) if isinstance(d, str) else None
        return d if d in AX else None
    def ok(a, b, d):
        if d is None: return True
        ax, s = AX[d]; return (G.nodes[b][ax] - G.nodes[a][ax]) * s > 0
    def junction(r, a):
        if (r, a) not in jc:
            x = set(old(r, a))
            if R.nodes_of(r) and R.nodes_of(a):
                A = np.array([(G.nodes[n]["y"], G.nodes[n]["x"]) for n in R.nodes_of(a)])
                for c in nx.weakly_connected_components(G.edge_subgraph(R.road_edges[r])):
                    if len(c) < 3 or x & c: continue
                    d = {n: float(ox.distance.great_circle(G.nodes[n]["y"], G.nodes[n]["x"], A[:, 0], A[:, 1]).min()) for n in c}
                    m = min(d.values()); x |= {n for n, v in d.items() if v <= m + 50} if m <= 1500 else set()
            jc[r, a] = x
        return jc[r, a]
    def segment(r, a, b, d):
        na, nb = junction(r, a), junction(r, b)
        if not na or not nb or r not in R.road_edges: return set()
        H = G.edge_subgraph(R.road_edges[r]); out = set()
        for S, T in ((na, nb), (nb, na)):
            best = None
            for x in S:
                L, p = nx.single_source_dijkstra(H, x, weight="length")
                for y in T:
                    if y in L and y != x and (best is None or L[y] < best[0]): best = (L[y], p[y])
            if best and ok(best[1][0], best[1][-1], d):
                pr = set(zip(best[1], best[1][1:])); out |= {e for e in R.road_edges[r] if e[:2] in pr}
        return out
    R.junction = junction
    def locate(road, frm, to, at, direction):
        s = R.s; road, frm, to, at = s(road), s(frm), s(to), s(at); d = dcode(direction)
        if road not in R.road_edges: return set(), "unknown-road"
        if frm and to: e, how = segment(road, frm, to, d), "segment"
        elif at: e, how = {x for x in R.at_edges(road, at) if ok(x[0], x[1], d)}, "at"
        else: return set(), "none"
        return (e, how) if e else (set(), "unresolved")
    R.locate = locate; return R
if __name__ == "__main__":
    import pandas as pd, pipeline as P
    R = install(P.rules("saddleridge"))
    for r in pd.read_csv("reference-saddleridge.csv").itertuples():
        e = R.locate(r.road, r[4], r.to, None, r.direction)[0]; print(r.id, len(e), round(sum(R.G.edges[x]["length"] for x in e) / 1000, 1))
    O = P.rules("lilac"); L = install(P.rules("lilac")); g = pd.read_csv(P.ROOT / "results/lilac/gold-annotation.csv"); g = g[(g.scoring == "scored") & g.category.isin(["road", "out_of_area"])]
    for _, r in g.iterrows():
        a = (r["entity"], r["from"], r["to"], r["at"], r["direction"]); o, n = O.locate(*a)[0], L.locate(*a)[0]
        if o or n: print(a, len(o), len(n), len(o & n), round(sum(L.G.edges[x]["length"] for x in o)/1000,1), round(sum(L.G.edges[x]["length"] for x in n)/1000,1))
