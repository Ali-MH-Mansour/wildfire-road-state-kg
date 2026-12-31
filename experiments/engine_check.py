"""Node-by-node (pySHACL) against set-query execution of the rules on the reference graph -> engine-check.json"""
import json
s = open("kg_check.py", encoding="utf-8").read(); s = s[:s.index('for name in ("reference", "system"):')]
g = {"__name__": "x", "__file__": "kg_check.py"}; exec(compile(s, "kg", "exec"), g)
r = g["K"].check_engines(g["rows"]("reference")); json.dump(r, open("engine-check.json", "w"), indent=1); print(r)
