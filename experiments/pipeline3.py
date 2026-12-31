"""Third event (Cranston Fire, CrisisFACTS-002). Same extractor versions, rules and location step as
pipeline.py and carriageway.py, read from them unchanged. Only the vocabulary of the area is new: road
graph, route numbers and the place names that this area uses instead of crossing streets."""
import re, sys
import pipeline as P, carriageway
HERE = P.HERE
ROUTES = [P.route(n, i) for n, i in ((74, "CA 74"), (243, "CA 243"), (371, "CA 371"))]
ALIASES = {"CA 74": {"CA 74"}, "CA 243": {"CA 243"}, "CA 371": {"CA 371"}}
PLACE_WORDS = [(r"cranston (?:fire )?station|cranston$", "Cranston Station"), (r"m(?:ountain|tn\.?) (?:center|ctr)", "Mountain Center"), (r"lake hemet", "Lake Hemet"),
               (r"paradise (?:corner|caf|valley)|371", "Paradise Corner"), (r"morris ranch", "Morris Ranch Road"), (r"borco", "Borco Street"), (r"pine cove", "Pine Cove"),
               (r"valle vista", "Valle Vista"), (r"marion ridge", "Marion Ridge Drive"), (r"saunders meadow", "Saunders Meadow Road"), (r"idyllwild", "Idyllwild"), (r"banning", "Banning"), (r"hemet", "Hemet")]

def rules():
    import types
    src = (P.CODE / "lilac_rules.py").read_text(encoding="utf-8")
    src = P.sub(src, 'ROOT / "data" / "lilac_area.graphml"', f'r"{HERE / "cranston_places.graphml"}"')
    src = re.sub(r"ALIASES = \{.*?\}\}\n", f"ALIASES = {ALIASES!r}\n", src, flags=re.S)
    m = types.ModuleType("rules_cranston"); m.__file__ = str(P.CODE / "lilac_rules.py"); exec(compile(src, "lilac_rules", "exec"), m.__dict__)
    old, G = m.junction, m.G; names = {n for _, n in PLACE_WORDS}
    pl = {}
    for n, d in G.nodes(data=True):
        for x in str(d.get("place") or "").split("|"): pl.setdefault(x, set()).add(n)
    m.junction = lambda r, a: (m.nodes_of(r) & pl.get(a, set())) if a in names else old(r, a)
    carriageway.install(m); return m

def extract(version):
    real = P.sub; S = {"done": False}
    def sub(src, a, b, n=1):
        if a == 'DATA / "lilac_area.graphml"': b = f'r"{HERE / "cranston_places.graphml"}"'
        if a == '"CrisisFACTS-001"': b = '"CrisisFACTS-002"'
        if a == "STATUS_CLOSED = ": b = f"ROUTE_PATTERNS = {ROUTES!r}\nPLACE_WORDS = {PLACE_WORDS!r}\ndef place(f):\n    return next((p for w, p in PLACE_WORDS if re.search(w, f.lower().strip())), None)\nSTATUS_CLOSED = "
        if a.startswith(r"(?:76|15)"): b = r"(?:74|243|371)\s?(E|W|N|S)"
        return real(src, a, b, n)
    P.sub = sub
    # place names are looked up when no road is found in a location phrase, in both versions
    comp = compile
    def compile_(src, name, mode):
        if name == "lilac_extract":
            src = src.replace("    return roads[0] if roads else None", "    return roads[0] if roads else place(fragment)")
            src = src.replace('return BARE.get(f) or BARE.get(re.sub(TYPE, "", f))', 'return BARE.get(f) or BARE.get(re.sub(TYPE, "", f)) or place(fragment)')
        return comp(src, name, mode)
    P.compile = compile_
    try: return P.extract("saddleridge", version)
    finally: P.sub = real; del P.compile

if __name__ == "__main__":
    import pandas as pd
    R = rules()
    for v in ("v1", "v2"):
        rep, s = extract(v); rep.to_csv(HERE / f"reports-cranston-{v}.csv", index=False); rd = rep[rep.kind == "road"].copy()
        x = [R.locate(r["road"], r["from"], r["to"], r["at"], r["direction"]) for _, r in rd.iterrows()]; rd["how"] = [h for _, h in x]; rd["n"] = [len(e) for e, _ in x]
        print(v, "sentences", s["stream_sentences"], "reports", len(rep), "road", len(rd), "shelter", s["shelter_reports"], rd.how.value_counts().to_dict(), rd.status.value_counts().to_dict(), flush=True)
    for _, r in rd[rd.road.isin(["CA 74", "CA 243", "ALL"])].iterrows(): print(r["ts"], r["source_type"][:2], r["road"], r["direction"], r["from"], "->", r["to"], "@", r["at"], r["status"], r["certainty"], r["how"], r["n"], "|", str(r["text"])[:90].replace("\n", " "))
