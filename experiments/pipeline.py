"""Runs the published extractor and rules (code/lilac_extract.py, code/lilac_rules.py)
on either event, unchanged or with the three corrections that the error analysis of the
Lilac Fire suggested. The files in code/ are read and patched in memory, never written.

v1 = the published extractor. v2 = v1 with
  C1  the plural cue "closures" is read as a closure;
  C2  a location phrase accepts a street name without its type word ("to Gird") and "b/n";
  C3  a news item is used only from the end of its day, because an article keeps the time of
      its first publication when it is edited later.
All three come from Lilac errors. The second event only changes the vocabulary of the area:
the road graph, the route numbers and the local abbreviations (fwy, rte, bl).
"""
import re, sys, tempfile, types
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CODE = ROOT / "code"
DAY = 86400

def route(n, pid):
    t = rf"(?!\s?(?::|am\b|pm\b|a\.m|p\.m|acres|%|,?\d))"
    d = "eb|wb|nb|sb|eastbound|westbound|northbound|southbound"
    return (rf"\b(?:i|interstate|sr|ca|hwy|highway|route|rte|state route)[\s\-.#]*{n}\b{t}|\bthe\s+{n}\b{t}"
            rf"|\b(?:{d}|both directions of)\s+(?:the\s+)?(?:i-?)?{n}\b{t}|#?\b{n}\s?(?:fwy|freeway)\b|\({n}\)"
            rf"|\b{n}\s+(?:is\s+)?closed|\b{n}\s?(?:nb|sb|eb|wb|n|s|e|w)\b|\b(?:to|from|at|past|of|and|&)\s+{n}\b{t}", pid)

SADDLE_ROUTES = [route(210, "I-210"), route(118, "CA 118"), route(405, "I-405"), route(14, "CA 14"), route(5, "I-5")]
SADDLE_ALIASES = {"I-5": {"I 5"}, "I-210": {"I 210"}, "CA 118": {"CA 118"}, "I-405": {"I 405"}, "CA 14": {"CA 14"}}

def sub(src, a, b, n=1):
    assert src.count(a) >= 1, a[:60]
    return src.replace(a, b) if n == 0 else src.replace(a, b, n)

def rules(event):
    src = (CODE / "lilac_rules.py").read_text(encoding="utf-8")
    if event == "saddleridge":
        src = sub(src, 'ROOT / "data" / "lilac_area.graphml"', f'r"{HERE / "saddleridge_area.graphml"}"')
        src = re.sub(r"ALIASES = \{.*?\}\}\n", f"ALIASES = {SADDLE_ALIASES!r}\n", src, flags=re.S)
    m = types.ModuleType("rules_" + event); m.__file__ = str(CODE / "lilac_rules.py")
    exec(compile(src, "lilac_rules", "exec"), m.__dict__)
    return m

def extract(event, version):
    src = (CODE / "lilac_extract.py").read_text(encoding="utf-8")
    tmp = tempfile.mkdtemp()
    src = sub(src, 'OUT = ROOT / "results" / "lilac"', f'OUT = Path(r"{tmp}")')
    src = sub(src, "print(json.dumps(summary, indent=2))", "pass")
    if event == "saddleridge":
        src = sub(src, '"CrisisFACTS-001"', '"CrisisFACTS-006"')
        src = sub(src, 'DATA / "lilac_area.graphml"', f'r"{HERE / "saddleridge_area.graphml"}"')
        src = sub(src, "STATUS_CLOSED = ", f"ROUTE_PATTERNS = {SADDLE_ROUTES!r}\nSTATUS_CLOSED = ")
        src = sub(src, '"ct": "court"}', '"ct": "court", "bl": "boulevard"}')
        src = sub(src, r"(?:76|15)\s?(E|W|N|S)", r"(?:5|14|118|210|405)\s?(E|W|N|S)")
    if version == "v2":
        src = sub(src, r"\b(closed|closure|closes", r"\b(closed|closures?|closes")                       # C1
        src = sub(src, r"(?:from|between|at)\s+(.{3,40}?)", r"(?:from|between|btw|b/n|at)\s+(.{2,40}?)")  # C2
        src = sub(src, r"(?:to|and|&amp;|&)\s+(.{3,40}?)", r"(?:to|and|&amp;|&)\s+(.{2,40}?)")
        src = sub(src, "def resolve(fragment):\n    roads = find_roads(fragment)\n    return roads[0] if roads else None",
'''TYPE = r"\\s+(road|street|avenue|boulevard|drive|highway|lane|parkway|way|court)$"
BARE = {}
for _n in STREETS:
    _b = re.sub(TYPE, "", _n)
    if _b != _n and len(_b) >= 4:
        BARE.setdefault(_b, set()).add(street_names[_n])
BARE = {k: next(iter(v)) for k, v in BARE.items() if len(v) == 1}


def resolve(fragment):
    roads = find_roads(fragment)
    if roads:
        return roads[0]
    f = norm_name(fragment).strip()
    return BARE.get(f) or BARE.get(re.sub(TYPE, "", f))''')
        src = sub(src, "    closed, opened = bool(", "    if r['source_type'] == 'News':\n        base['ts'] = news_time(base['ts'])\n    closed, opened = bool(")  # C3
        src = sub(src, "    # ---- area-wide lift", "    if r['source_type'] == 'News':\n        base['ts'] = news_time(base['ts'])\n    # ---- area-wide lift")
        src = sub(src, "    if r['source_type'] == 'News':\n        base['ts'] = news_time(base['ts'])\n    closed,", "    closed,")
    ns = {"__name__": "extract", "__file__": str(CODE / "lilac_extract.py"),
          "news_time": lambda ts: ((ts + 3600) // DAY + 1) * DAY}   # date-only items are stamped 23:00 or 00:00
    so = sys.stdout
    class Q:                                                     # the script re-configures stdout
        def reconfigure(self, **k): pass
        def write(self, *a): pass
        def flush(self): pass
    sys.stdout = Q()
    try: exec(compile(src, "lilac_extract", "exec"), ns)
    finally: sys.stdout = so
    import pandas as pd
    rep = pd.read_csv(Path(tmp) / "reports.csv")
    return rep.sort_values("ts", kind="stable").reset_index(drop=True), ns["summary"]

if __name__ == "__main__":
    import pandas as pd
    for ev in ("lilac", "saddleridge"):
        R = rules(ev)
        for v in ("v1", "v2"):
            rep, s = extract(ev, v)
            rep.to_csv(HERE / f"reports-{ev}-{v}.csv", index=False)
            rd = rep[rep.kind == "road"]
            how = [R.locate(r["road"], r["from"], r["to"], r["at"], r["direction"])[1] for _, r in rd.iterrows()]
            print(ev, v, "sentences", s["stream_sentences"], "reports", len(rep), "road", len(rd), "shelter", s["shelter_reports"],
                  pd.Series(how).value_counts().to_dict(), rd.status.value_counts().to_dict(), flush=True)
    old = pd.read_csv(ROOT / "results/lilac/reports.csv"); new = pd.read_csv(HERE / "reports-lilac-v1.csv")
    print("v1 = committed reports:", len(old) == len(new) and sorted(old.text) == sorted(new.text))
