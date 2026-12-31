"""Shared road-network and state rules for the Lilac Wildfire experiments.

- road_edges: road id (OSM name / ref, plus aliases) -> directed edges
- locate(): edges a report refers to (segment between two cross roads, or a junction)
- direction filter: NB/SB/EB/WB keep only edges heading that way
- resolve_states(): edge states at time t under the ontology rules
    * latest report wins, but only if its certainty is >= the older one
    * AreaLift supersedes earlier fire-caused closures; covered edges -> OpenInferred
"""
from pathlib import Path

import networkx as nx
import osmnx as ox

ROOT = Path(__file__).resolve().parent.parent
G = ox.load_graphml(ROOT / "data" / "lilac_area.graphml")

ALIASES = {"CA 76": {"CA 76", "SR 76", "State Route 76", "Pala Road", "Mission Avenue"},
           "I-15": {"I 15", "Interstate 15", "Escondido Freeway"},
           "I-5": {"I 5", "Interstate 5", "San Diego Freeway"}}
CERT_RANK = {"hedged": 0, "inferred": 1, "lift-inferred": 1, "stated": 2}


def _ids(d):
    out = set()
    for k in ("name", "ref"):
        v = d.get(k)
        for x in (v if isinstance(v, list) else [v] if v else []):
            out.update(p.strip() for p in str(x).split(";"))
    return out


road_edges = {}
for u, v, k, d in G.edges(keys=True, data=True):
    ids = _ids(d)
    for rid, al in ALIASES.items():
        if ids & al:
            road_edges.setdefault(rid, set()).add((u, v, k))
    for i in ids:
        road_edges.setdefault(i, set()).add((u, v, k))


def nodes_of(rid):
    return {n for e in road_edges.get(rid, ()) for n in e[:2]}


JUNCTION_M = 400  # interchanges: a freeway and a crossing road share no node in OSM


def junction(rid, a):
    """Nodes of road rid where road a meets it: shared nodes, else rid nodes within
    JUNCTION_M of a node of a (grade-separated interchanges, ramps in between)."""
    ns, na = nodes_of(rid), nodes_of(a)
    shared = ns & na
    if shared or not ns or not na:
        return shared
    import numpy as np
    A = np.array([(G.nodes[n]["y"], G.nodes[n]["x"]) for n in na])
    out = set()
    for n in ns:
        y, x = G.nodes[n]["y"], G.nodes[n]["x"]
        d = ox.distance.great_circle(y, x, A[:, 0], A[:, 1])
        if d.min() <= JUNCTION_M:
            out.add(n)
    return out


def heading(e):
    a, b = G.nodes[e[0]], G.nodes[e[1]]
    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
    if abs(dy) >= abs(dx):
        return "NB" if dy > 0 else "SB"
    return "EB" if dx > 0 else "WB"


DIR_MAP = {"NORTHBOUND": "NB", "SOUTHBOUND": "SB", "EASTBOUND": "EB", "WESTBOUND": "WB"}  # a bare "N" describes extent ("76 N. to Reche"), not traffic direction


def by_direction(edges, direction):
    d = DIR_MAP.get(str(direction).upper(), str(direction).upper()) if isinstance(direction, str) else None
    if d not in {"NB", "SB", "EB", "WB"}:
        return set(edges)
    return {e for e in edges if heading(e) == d}


def segment_edges(rid, a, b):
    na, nb = junction(rid, a), junction(rid, b)
    if not na or not nb or rid not in road_edges:
        return set()
    H = G.edge_subgraph(road_edges[rid]).to_undirected()
    best = None
    for x in na:
        for y in nb:
            try:
                p = nx.shortest_path(H, x, y, weight="length")
                if best is None or len(p) < len(best):
                    best = p
            except nx.NetworkXNoPath:
                pass
    if not best:
        return set()
    pairs = set(zip(best, best[1:])) | set(zip(best[1:], best))
    return {e for e in road_edges[rid] if (e[0], e[1]) in pairs}


def at_edges(rid, a, radius_m=1000):
    ns = junction(rid, a)
    if not ns or rid not in road_edges:
        return set()
    H = G.edge_subgraph(road_edges[rid]).to_undirected()
    near = set()
    for x in ns:
        near |= set(nx.single_source_dijkstra_path_length(H, x, cutoff=radius_m, weight="length"))
    return {e for e in road_edges[rid] if e[0] in near and e[1] in near}


def s(v):
    return v if isinstance(v, str) and v else None


def locate(road, frm, to, at, direction):
    """Return (edges, how). how in segment | at | none | unresolved | unknown-road."""
    road, frm, to, at = s(road), s(frm), s(to), s(at)
    if road not in road_edges:
        return set(), "unknown-road"
    if frm and to:
        e, how = segment_edges(road, frm, to), "segment"
    elif at:
        e, how = at_edges(road, at), "at"
    else:
        return set(), "none"
    if not e:
        return set(), "unresolved"
    return by_direction(e, direction), how


def resolve_states(reports, t, use_certainty=True, use_lift=True):
    """reports: iterable of dicts with ts, edges, status, certainty, cause.
    Returns {edge: (status, certainty)} for edges with any report at or before t.
    A lift-inferred state yields to any later report; two reports at the same
    time and rank with different statuses read as Uncertain."""
    state = {}   # edge -> (status, certainty, cause, ts)
    for r in sorted((r for r in reports if r["ts"] <= t), key=lambda r: r["ts"]):
        if r["status"] == "AreaLift":
            if use_lift:
                for e, (st, c, cause, ts) in list(state.items()):
                    if st in ("Closed", "PartialClosure", "Uncertain") and cause in ("fire", "unknown"):
                        state[e] = ("OpenInferred", "lift-inferred", cause, r["ts"])
            continue
        for e in r["edges"]:
            new = (r["status"], r["certainty"], r.get("cause", "unknown"), r["ts"])
            if use_certainty and e in state and state[e][1] != "lift-inferred":
                rn, ro = CERT_RANK.get(r["certainty"], 2), CERT_RANK.get(state[e][1], 2)
                if rn < ro:
                    continue  # a hedged newer report does not overwrite a stated older one
                if rn == ro and r["ts"] == state[e][3] and r["status"] != state[e][0]:
                    new = ("Uncertain", r["certainty"], new[2], r["ts"])   # tie
            state[e] = new
    return {e: (st, c) for e, (st, c, _, _) in state.items()}


BLOCKED = {"Closed"}
