"""Rule-based extraction of road-status and shelter-status reports from the
CrisisFACTS stream sentences of event 001 (Lilac Wildfire, December 2017).

No LLM. Road names are resolved against the OpenStreetMap gazetteer of the study
area (route refs and street names), so every extracted road is either a road that
exists in the network or is marked unresolved.

Output: results/lilac/reports.csv  (one row per report; a sentence can give several)
Run:    python lilac_extract.py
"""
import gzip
import json
import re
import sys
from pathlib import Path

import osmnx as ox
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "results" / "lilac"
OUT.mkdir(parents=True, exist_ok=True)
EVENT = "CrisisFACTS-001"

# ------------------------------------------------------------------ stream
rows = [json.loads(line) for line in gzip.open(DATA / "crisisfacts" / "baseline-run1-2022.json.gz", "rt", encoding="utf-8")]
stream = (pd.DataFrame([r for r in rows if r["requestID"].startswith(EVENT + "-")])
          .drop_duplicates("factText").sort_values("unixTimestamp").reset_index(drop=True))
stream["source_type"] = stream["streamID"].str.split("-").str[2]

# ------------------------------------------------------------------ gazetteer
G = ox.load_graphml(DATA / "lilac_area.graphml")
SUFFIX = {"rd": "road", "st": "street", "ave": "avenue", "blvd": "boulevard", "dr": "drive",
          "hwy": "highway", "ln": "lane", "pkwy": "parkway", "wy": "way", "ct": "court"}


def norm_name(s):
    s = re.sub(r"[.,]", " ", s.lower())
    toks = [SUFFIX.get(t, t) for t in s.split()]
    toks = ["west" if t == "w" else "east" if t == "e" else "north" if t == "n" else "south" if t == "s" else t for t in toks]
    return " ".join(toks)


street_names = {}
for _, _, d in G.edges(data=True):
    for k in ("name",):
        v = d.get(k)
        for n in (v if isinstance(v, list) else [v] if v else []):
            street_names[norm_name(n)] = n
# longest names first so "old highway 395" wins over "highway 395"
STREETS = sorted(street_names, key=len, reverse=True)

# numbered routes as people write them -> canonical id used in the KG
ROUTE_PATTERNS = [
    (r"\bold\s+(hwy|highway|why)\.?\s*395\b|\bold\s+395\b|#?\b(hwy|highway)\s*395\b|\bthe\s+395\b", "Old Highway 395"),
    (r"\b(sr|ca|hwy|highway|route|state route)[\s\-.#]*76\b|\bthe\s+76\b|\b(eb|wb|both directions of)\s+76\b|#hwy76\b|\b76\s+(closed|is closed)|\b76\s?(e|w|eb|wb|east|west)\b|\b(to|from|at|past|of)\s+76\b", "CA 76"),
    (r"\b(i|interstate)[\s\-]*15\b|\b(sb|nb)\s+(i-?)?15\b|\bthe\s+15\b|#i15\b|\b15\s?(s|n|sb|nb|south|north)\b|\b(to|from|at)\s+15\b", "I-15"),
    (r"\b(i|interstate)[\s\-]*5\b|\b(sb|nb)\s+5\b", "I-5"),
]
STATUS_CLOSED = re.compile(r"\b(closed|closure|closes|closing|shut down|blocked)\b", re.I)
STATUS_OPEN = re.compile(r"\b(re-?opened|re-?opens|reopening|is open|are open|now open|open again|lifted)\b", re.I)
DIRECTION = re.compile(r"\b(EB|WB|NB|SB|eastbound|westbound|northbound|southbound|both directions)\b|\b(?:76|15)\s?(E|W|N|S)\b(?!\.)", re.I)
DIR_LETTER = {"E": "EB", "W": "WB", "N": "NB", "S": "SB"}
SEGMENT = re.compile(r"\b(?:from|between|at)\s+(.{3,40}?)\s+(?:to|and|&amp;|&)\s+(.{3,40}?)(?=[.,;:!]|\s+(?:near|in|due|because|closed|is closed|remains|both|#)|$)", re.I)
AT = re.compile(r"\b(?:at|near|past|(?:north|south|east|west) of)\s+(.{3,30}?)(?=[.,;:!]|\s+(?:due|because|in|#)|$)", re.I)


def road_mentions(text):
    """(start, end, road id) for every road mention, in order of appearance.
    Positions refer to text.lower() for routes and to norm_name(text) for streets;
    both keep word order, which is all the caller relies on."""
    hits = []
    low = text.lower()
    for pat, rid in ROUTE_PATTERNS:
        for m in re.finditer(pat, low):
            hits.append((m.start(), m.end(), rid))
    nlow = norm_name(text)
    for n in STREETS:
        if len(n) < 6:
            continue
        for m in re.finditer(r"\b" + re.escape(n) + r"\b", nlow):
            if not any(a <= m.start() < b for a, b, _ in hits):
                hits.append((m.start(), m.end(), street_names[n]))
    return sorted(hits)


def find_roads(text):
    """Return canonical road ids mentioned in text, in order of appearance."""
    return list(dict.fromkeys(r for _, _, r in road_mentions(text)))


ABBR = re.compile(r"\b(Rd|Ave|Blvd|Hwy|St|Dr|Ln|Pkwy|E|W|N|S|Mt)\.", re.I)


def clauses(text):
    """Split a sentence into clauses that each describe one road."""
    t = ABBR.sub(r"\1", text.replace("&amp;", "&"))
    return [c.strip() for c in re.split(r"[.;!•\n]|\s{2,}|\s+-\s+|\s+\u2022\s+", t) if c and c.strip()]


def resolve(fragment):
    roads = find_roads(fragment)
    return roads[0] if roads else None


LANES = re.compile(r"\b(\d|two|three|four|right|left|several|some|multiple)\s+(right\s+|left\s+)?lanes?\b|\blanes? (are |is )?(closed|blocked)", re.I)
HEDGE = re.compile(r"\b(should be|may be|might be|reportedly|unconfirmed|rumou?r|not sure|i think|possibly)\b|(^|[#\s])(is|are)\s+(the\s+)?\S+[^.?!]{0,40}\b(closed|open)\b[^.!]*\?", re.I)
AREA_LIFT = re.compile(r"\ball\b[^.]{0,60}\b(road )?closures?\b[^.]{0,40}\b(lifted|re-?opened|are now open|have been lifted)|\ball (roads|roadways)[^.]{0,40}\b(are )?(now )?(re-?)?open", re.I)

CAUSE_FIRE = re.compile(r"fire|evacuat|burn|flames|smoke|cal ?fire", re.I)
CAUSE_OTHER = re.compile(r"\b(accident|crash|collision|stall(ed)?|debris|disabled vehicle|construction|roadwork)\b", re.I)

SHELTER_CUE = re.compile(r"evacuation (center|centre|point|shelter)s?|shelters?\b", re.I)
SHELTER_NAME = re.compile(r"([A-Z][\w'&.]*(?:\s+(?:[A-Z][\w'&.]*|of|de|del|la))*\s+(?:High School|Middle School|Elementary|Community Center|Community Park|Casino|Church|Fellowship|Fairgrounds|Center|College))")
SHELTER_NEG = re.compile(r"\b(not a shelter|is not an evacuation|will not be an evacuation|closed|at capacity|full|no longer)\b", re.I)
SHELTER_FULL = re.compile(r"\b(filled( up)?|is full|are full|now full|at (full )?capacity|no longer accepting|reached capacity)\b", re.I)
SHELTER_POS = re.compile(r"\b(open(ed)?|set up|has been established|is an evacuation|are evacuation|evacuation (center|centre|point|shelter)s?:)", re.I)

reports = []
for _, r in stream.iterrows():
    t = r["factText"]
    base = {"ts": int(r["unixTimestamp"]), "source_type": r["source_type"], "stream_id": r["streamID"], "text": t}
    # ---- area-wide lift: no road named, scoped to this event later
    if AREA_LIFT.search(t):
        reports.append({**base, "kind": "road", "road": "ALL", "status": "AreaLift", "certainty": "stated", "cause": "fire",
                        "direction": None, "from": None, "to": None, "at": None})
    # ---- road status
    closed, opened = bool(STATUS_CLOSED.search(t)), bool(STATUS_OPEN.search(t))
    if (closed or opened) and not AREA_LIFT.search(t):
        status = "Open" if opened and not re.search(r"remains? closed|still closed", t, re.I) and not closed else "Closed"
        if opened and closed:
            status = "Mixed"  # e.g. "WB closed, EB open": kept, flagged by SHACL
        raw_status = status             # pre-ontology reading, used by baselines S1-S3
        if status == "Closed" and LANES.search(t) and not re.search(r"all lanes|both directions", t, re.I):
            status = "PartialClosure"
        certainty = "hedged" if HEDGE.search(t) else "stated"
        cause = "other" if CAUSE_OTHER.search(t) else "fire" if CAUSE_FIRE.search(t) else "unknown"
        if certainty == "hedged":
            status = "Uncertain"
        sentence_dir = DIRECTION.search(t)
        for c in clauses(t):
            c_closed, c_open = bool(STATUS_CLOSED.search(c)), bool(STATUS_OPEN.search(c))
            if not (c_closed or c_open):
                continue
            c_status = "Mixed" if (c_closed and c_open) else "Closed" if c_closed else "Open"
            if re.search(r"remains? closed|still closed", c, re.I):
                c_status = "Closed"
            c_raw = c_status
            if c_status == "Closed" and LANES.search(c) and not re.search(r"all lanes|both directions", c, re.I):
                c_status = "PartialClosure"
            if certainty == "hedged":
                c_status = "Uncertain"
            low = c.lower()
            seg = SEGMENT.search(low)
            at = None if seg else AT.search(low)
            frm = resolve(seg.group(1)) if seg else None
            to = resolve(seg.group(2)) if seg else None
            at_road = resolve(at.group(1)) if at else None
            span = seg.span() if seg else at.span() if at else (-1, -1)
            # main road = first mention outside the location phrase
            rest = low[:span[0]] + " | " + low[span[1]:] if span[0] >= 0 else low
            ms = find_roads(rest)
            main = [r for r in ms if r not in {frm, to, at_road}][:1] or ms[:1]
            if not main:
                continue
            dm = DIRECTION.search(c) or sentence_dir
            dirn = None
            if dm:
                dirn = (dm.group(1) or DIR_LETTER.get((dm.group(2) or "").upper(), "")).upper() or None
            reports.append({**base, "kind": "road", "road": main[0], "status": c_status, "raw_status": c_raw,
                            "certainty": certainty, "cause": cause, "direction": dirn,
                            "from": frm if frm != main[0] else None, "to": to if to != main[0] else None,
                            "at": at_road if at_road != main[0] else None, "clause": c})
        if not find_roads(t) and re.search(r"\b(road|rd|hwy|highway|freeway|lanes?)\b", t, re.I):
            reports.append({**base, "kind": "road", "road": None, "status": status, "raw_status": raw_status,
                            "certainty": certainty, "cause": cause, "direction": None,
                            "from": None, "to": None, "at": None})
    # ---- shelter status
    if SHELTER_CUE.search(t):
        for name in dict.fromkeys(SHELTER_NAME.findall(t)):
            s = "NotAShelter" if re.search(r"not a shelter|not an evacuation|will not be an evacuation", t, re.I) else \
                "Full" if SHELTER_FULL.search(t) else "Closed" if SHELTER_NEG.search(t) else "Open" if SHELTER_POS.search(t) else "Mentioned"
            reports.append({**base, "kind": "shelter", "shelter": name.strip(), "status": s})

rep = pd.DataFrame(reports)
rep.to_csv(OUT / "reports.csv", index=False)
summary = {
    "stream_sentences": len(stream),
    "by_source": stream["source_type"].value_counts().to_dict(),
    "reports": len(rep),
    "road_reports": int((rep.kind == "road").sum()),
    "road_reports_resolved": int(((rep.kind == "road") & rep.road.notna()).sum()),
    "road_status": rep[rep.kind == "road"].status.value_counts().to_dict(),
    "road_cause": rep[rep.kind == "road"].cause.value_counts().to_dict(),
    "road_certainty": rep[rep.kind == "road"].certainty.value_counts().to_dict(),
    "roads": rep[rep.kind == "road"].road.value_counts().head(25).to_dict(),
    "with_segment": int(((rep.kind == "road") & rep["from"].notna() & rep["to"].notna()).sum()),
    "with_at": int(((rep.kind == "road") & rep["at"].notna()).sum()),
    "shelter_reports": int((rep.kind == "shelter").sum()),
    "shelters": rep[rep.kind == "shelter"].shelter.value_counts().head(25).to_dict(),
    "shelter_status": rep[rep.kind == "shelter"].status.value_counts().to_dict(),
}
(OUT / "extract-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(summary, indent=2))
