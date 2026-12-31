"""Download the road network of the second event (Saddleridge Fire, 2019) once.
Motorways to secondary roads plus the named tertiary roads, directed edges, OpenStreetMap."""
import osmnx as ox
ox.settings.use_cache = True
ox.settings.requests_timeout = 300
f = '["highway"~"motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary"]'
G = ox.graph_from_bbox((-118.72, 34.22, -118.36, 34.42), custom_filter=f, simplify=True, retain_all=False)
ox.save_graphml(G, "saddleridge_area.graphml")
print(G.number_of_nodes(), G.number_of_edges())
