"""Download the road network of the third event (Cranston Fire, 2018) once.
Same road classes as the second event, directed edges, OpenStreetMap."""
import osmnx as ox
ox.settings.use_cache = True
ox.settings.requests_timeout = 300
f = '["highway"~"motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary"]'
G = ox.graph_from_bbox((-117.00, 33.54, -116.50, 33.95), custom_filter=f, simplify=True, retain_all=False)
ox.save_graphml(G, "cranston_area.graphml")
print(G.number_of_nodes(), G.number_of_edges())
