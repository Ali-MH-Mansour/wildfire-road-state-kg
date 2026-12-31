"""Third event: the closure reports name places (Mountain Center, Lake Hemet, Pine Cove), not
crossing streets. Each place is put on the highway as a node: the nearest point of CA 74 or CA 243
within 2.5 km splits the OSM edge, both directions, lengths kept. Points: OpenStreetMap.
Reads cranston_area.graphml, writes cranston_places.graphml."""
import osmnx as ox
from shapely.geometry import LineString, Point
from shapely.ops import substring
PLACES = {  # name: (lat, lon) from OpenStreetMap
    "Hemet": (33.7480, -116.9724), "Valle Vista": (33.7480, -116.8881), "Borco Street": (33.7422, -116.8584),
    "Cranston Station": (33.7379, -116.8391), "Mountain Center": (33.7042, -116.7259), "Lake Hemet": (33.6696, -116.6744),
    "Morris Ranch Road": (33.6155, -116.6283), "Paradise Corner": (33.5695, -116.5914),
    "Saunders Meadow Road": (33.7359, -116.7230), "Idyllwild": (33.7403, -116.7189), "Marion Ridge Drive": (33.7610, -116.7378),
    "Pine Cove": (33.7606, -116.7378), "Banning": (33.9238, -116.8953)}
def refs(d):
    v = d.get("ref"); return {p.strip() for x in (v if isinstance(v, list) else [v] if v else []) for p in str(x).split(";")}
def main():
    G = ox.load_graphml("cranston_area.graphml"); K = .83; nid = 1
    line = lambda u, v, d: d.get("geometry") or LineString([(G.nodes[u]["x"], G.nodes[u]["y"]), (G.nodes[v]["x"], G.nodes[v]["y"])])
    dist = lambda p, q: float(ox.distance.great_circle(p[0], p[1], q[0], q[1]))
    for ref in ("CA 74", "CA 243"):
        for name, (la, lo) in PLACES.items():
            best = None
            for u, v, k, d in G.edges(keys=True, data=True):
                if ref not in refs(d): continue
                L = line(u, v, d); f = L.project(Point(lo, la), normalized=True); q = L.interpolate(f, normalized=True)
                m = dist((la, lo), (q.y, q.x))
                if best is None or m < best[0] - 1: best = (m, u, v, q)
            m, u, v, q = best
            if m > 2500: continue
            hit = [n for n in (u, v) if dist((G.nodes[n]["y"], G.nodes[n]["x"]), (q.y, q.x)) < 150]
            if hit: G.nodes[hit[0]]["place"] = "|".join(filter(None, [G.nodes[hit[0]].get("place"), name])); print(ref, name, round(m), "node"); continue
            new = -nid; nid += 1; G.add_node(new, x=q.x, y=q.y, street_count=2, place=name)
            for a, b in ((u, v), (v, u)):
                for k, d in list((G.get_edge_data(a, b) or {}).items()):
                    if ref not in refs(d): continue
                    L = line(a, b, d); f = L.project(q, normalized=True); G.remove_edge(a, b, k)
                    for x, y, s, t in ((a, new, 0, f), (new, b, f, 1)): G.add_edge(x, y, **{**d, "geometry": substring(L, s, t, normalized=True), "length": d["length"] * (t - s)})
            print(ref, name, round(m), "split")
    ox.save_graphml(G, "cranston_places.graphml"); print(len(G), G.number_of_edges())
if __name__ == "__main__": main()
