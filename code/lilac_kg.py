"""Lilac Wildfire knowledge graph, version 2 (decisions OD01-OD06).

Reports become observations about directed road segments, unlocalised road
reports become observations about the whole road, shelter reports observations about
shelters. The supersession operator in em-rules.ttl (SHACL-AF, three strata) derives
em:directlySupersedes and em:validUntil; em-shapes.ttl then validates the result closed-world.
Edge and shelter states at time t are read back with SPARQL.

    python lilac_kg.py            build system KG + reference KG, validate, compare with
                                  the procedural rules in lilac_rules.resolve_states
Output: results/lilac/kg-v2-summary.json, results/lilac/kg-v2-system.ttl, shacl-v2-*.txt
"""
import json
import re
import sys
import time
from datetime import datetime, timezone

import pandas as pd
from pyshacl import shacl_rules, validate
from rdflib import RDF, Graph, Literal, Namespace, URIRef
from rdflib.namespace import XSD

from lilac_rules import ROOT, locate, resolve_states, road_edges

EM = Namespace("http://example.org/em#")
EX = Namespace("http://example.org/lilac#")
CODE = ROOT / "code"
OUT = ROOT / "results" / "lilac"

ONTO = Graph().parse(CODE / "em-ontology.ttl")
SHAPES = Graph().parse(CODE / "em-shapes.ttl")
RULES = Graph().parse(CODE / "em-rules.ttl")

ROAD_STATUS = {"Open": EM.Open, "Closed": EM.Closed, "PartialClosure": EM.PartialClosure, "Uncertain": EM.Uncertain}
SHELTER_STATUS = {"Open": EM.ShelterOpen, "Closed": EM.ShelterClosed, "Full": EM.ShelterFull, "Uncertain": EM.Uncertain}
CERT = {"stated": EM.Stated, "hedged": EM.Hedged, "inferred": EM.Inferred, "lift-inferred": EM.LiftInferred}
DIRS = {"NB": EM.NB, "SB": EM.SB, "EB": EM.EB, "WB": EM.WB, "BOTH": EM.Both, "BOTH DIRECTIONS": EM.Both,
        "NORTHBOUND": EM.NB, "SOUTHBOUND": EM.SB, "EASTBOUND": EM.EB, "WESTBOUND": EM.WB}
AREA, FIRE, OTHER = EX.StudyArea, EX.LilacFire, EX.OtherIncident


def slug(x):
    return re.sub(r"[^A-Za-z0-9]+", "_", str(x)).strip("_")


def seg_iri(e):
    return EX[f"seg_{e[0]}_{e[1]}_{e[2]}"]


def road_iri(r):
    return EX[f"road_{slug(r)}"]


def norm_shelter(x):
    x = str(x).lower().replace("the ", "").replace("great oaks", "great oak").replace("oside", "oceanside")
    x = x.replace("stagecoach community center", "stagecoach community park").replace("pachenga", "pechanga")
    return re.sub(r"\s+", " ", x).strip()


def shelter_iri(name):
    return EX[f"shelter_{slug(norm_shelter(name))}"]


def iso(ts):
    return Literal(datetime.fromtimestamp(int(ts), timezone.utc).isoformat(), datatype=XSD.dateTime)


class KG:
    """Builds one KG; rows are dicts with: id, kind (road|shelter|lift), place, edges,
    status, certainty, cause, direction, t, end."""

    def __init__(self, name):
        self.name, self.g = name, Graph()
        self.g += ONTO
        g = self.g
        g.add((AREA, RDF.type, EM.Area))
        g.add((FIRE, RDF.type, EM.Wildfire))
        g.add((OTHER, RDF.type, EM.TrafficIncident))
        self.n_obs = 0
        self.skipped = {}

    def _skip(self, why):
        self.skipped[why] = self.skipped.get(why, 0) + 1

    def _road(self, r):
        if r in road_edges:
            self.g.add((road_iri(r), RDF.type, EM.Road))
            self.g.add((road_iri(r), EM.withinArea, AREA))   # the study map is the area
        return road_iri(r)                                      # unknown roads stay untyped: SHACL rejects

    def _seg(self, e, road):
        s = seg_iri(e)
        if (s, RDF.type, EM.RoadSegment) not in self.g:
            self.g.add((s, RDF.type, EM.RoadSegment))
            self.g.add((s, EM.osmEdge, Literal(f"{e[0]}-{e[1]}-{e[2]}")))
            self.g.add((s, EM.withinArea, AREA))
            if road in road_edges:
                self.g.add((s, EM.partOfRoad, road_iri(road)))
        return s

    def _obs(self, rep, k, cls, place, status, row):
        g, o = self.g, EX[f"{rep.split('#')[-1]}_o{k}"]
        g.add((URIRef(rep), EM.hasObservation, o))
        g.add((o, RDF.type, cls))
        g.add((o, RDF.type, EM.Observation))
        g.add((o, EM.about, place))
        g.add((o, EM.status, status))
        g.add((o, EM.certainty, CERT.get(row["certainty"], EM.Stated)))
        g.add((o, EM.t, Literal(int(row["t"]))))
        g.add((o, EM.intervalEnd, Literal(int(row["end"]))))
        g.add((o, EM.reportedAt, iso(row["t"])))
        if row.get("cause") == "fire":
            g.add((o, EM.hasCause, FIRE))
        elif row.get("cause") == "other":
            g.add((o, EM.hasCause, OTHER))
        d = DIRS.get(str(row.get("direction") or "").upper())
        if d is not None and cls == EM.RoadObservation:
            g.add((o, EM.direction, d))
        self.n_obs += 1

    def add(self, row):
        g, rep = self.g, EX[f"{self.name}_{row['id']}"]
        if row["kind"] == "lift":
            g.add((rep, RDF.type, EM.AreaLiftReport))
            g.add((rep, EM.liftsClosuresOf, FIRE))
            g.add((rep, EM.liftArea, AREA))
            g.add((rep, EM.t, Literal(int(row["t"]))))
            g.add((rep, EM.intervalEnd, Literal(int(row["end"]))))
            return
        g.add((rep, RDF.type, EM.StatusReport))
        if row["kind"] == "shelter":
            st = SHELTER_STATUS.get(row["status"])
            if st is None:
                return self._skip(f"shelter status {row['status']}")
            sh = shelter_iri(row["place"])
            g.add((sh, RDF.type, EM.Shelter))   # shelter gazetteer = shelter names in the stream
            return self._obs(str(rep), 0, EM.ShelterObservation, sh, st, row)
        st = ROAD_STATUS.get(row["status"])
        if st is None:
            return self._skip(f"road status {row['status']}")
        road = row["place"]
        if not isinstance(road, str) or not road:
            return self._skip("road not named")
        if row["edges"]:
            for k, e in enumerate(sorted(row["edges"])):
                self._obs(str(rep), k, EM.RoadObservation, self._seg(e, road), st, row)
        else:
            self._obs(str(rep), 0, EM.RoadObservation, self._road(road), st, row)

    # -------------------------------------------------------------- operator
    def run_rules(self, engine="sparql"):
        """Run the strata in sh:order, each on the output of the one before.

        engine="sparql": each sh:SPARQLRule runs ONCE as a set-at-a-time query, with
          $this unbound and restricted to the rule's sh:targetClass. This is the union of
          the per-focus-node executions that SHACL-AF defines, so it derives the same
          triples; it is just faster (checked against pyshacl by check_engines()).
        engine="pyshacl": pyshacl.shacl_rules, one execution per focus node."""
        t0 = time.time()
        before = len(self.g)
        SH = Namespace("http://www.w3.org/ns/shacl#")
        rules = []
        for shape, _, rule in RULES.triples((None, SH.rule, None)):
            rules.append((int(RULES.value(rule, SH.order)), shape, rule))
        for order in sorted({o for o, _, _ in rules}):
            if engine == "pyshacl":
                stratum = Graph()
                for t in RULES:
                    stratum.add(t)
                for o, shape, rule in rules:
                    if o != order:
                        stratum.remove((shape, SH.rule, rule))
                self.g = shacl_rules(self.g, shacl_graph=stratum, advanced=True, iterate_rules=False)
                continue
            new_triples = Graph()
            for o, shape, rule in rules:
                if o != order:
                    continue
                target = RULES.value(shape, SH.targetClass)
                q = str(RULES.value(rule, SH.construct)).replace("$this", "?this")
                i = q.index("WHERE {") + len("WHERE {")
                q = q[:i] + f"\n ?this a <{target}> ." + q[i:]
                for t in self.g.query(q):
                    new_triples.add(t)
            self.g += new_triples
        self.rule_seconds = round(time.time() - t0, 1)
        self.derived = len(self.g) - before
        return self

    def validate(self):
        conforms, vg, vt = validate(self.g, shacl_graph=SHAPES, inference="none", advanced=True,
                                    allow_warnings=True)
        (OUT / f"shacl-v2-{self.name}.txt").write_text(vt, encoding="utf-8")
        SH = Namespace("http://www.w3.org/ns/shacl#")
        msgs = {}
        for res in vg.subjects(RDF.type, SH.ValidationResult):
            m = str(vg.value(res, SH.resultMessage))
            msgs[m] = msgs.get(m, 0) + 1
        return msgs

    # -------------------------------------------------------------- read back
    # Preference among valid observations of one place: non-derived before lift-derived
    #, then certainty rank, then time. Several maximal observations with different
    # statuses are a tie and read as Uncertain.
    STATE_Q = """
        PREFIX em: <http://example.org/em#>
        SELECT ?p ?s ?c WHERE {
            ?o em:about ?p ; em:status ?s ; em:certainty ?c ; em:intervalEnd ?a .
            ?c em:rank ?r .
            ?p a ?kind .
            FILTER (?a <= %(t)d)
            OPTIONAL { ?o em:validUntil ?u }
            FILTER (!BOUND(?u) || ?u > %(t)d)
            BIND (IF(EXISTS { ?o em:derivedFrom ?l }, 0, 1) AS ?k)
            FILTER NOT EXISTS {          # a preferred valid observation of the same place
                ?o2 em:about ?p ; em:certainty ?c2 ; em:intervalEnd ?a2 .
                ?c2 em:rank ?r2 .
                FILTER (?o2 != ?o && ?a2 <= %(t)d)
                OPTIONAL { ?o2 em:validUntil ?u2 }
                FILTER (!BOUND(?u2) || ?u2 > %(t)d)
                BIND (IF(EXISTS { ?o2 em:derivedFrom ?l2 }, 0, 1) AS ?k2)
                FILTER (?k2 > ?k || (?k2 = ?k && (?r2 > ?r || (?r2 = ?r && ?a2 > ?a))))
            }
            VALUES ?kind { %(kind)s }
        }"""

    def states(self, t, kind):
        """{place IRI: (status local name, certainty local name)} valid at t; a tie of
        maximal observations with different statuses reads as Uncertain."""
        best = {}
        for p, s, c in self.g.query(self.STATE_Q % {"t": int(t), "kind": kind}):
            best.setdefault(p, set()).add((str(s).split("#")[-1], str(c).split("#")[-1]))
        out = {}
        for p, v in best.items():
            sts = {s for s, _ in v}
            out[p] = next(iter(v)) if len(sts) == 1 else ("Uncertain", sorted(v)[0][1])
        return out

    def edge_states(self, t):
        seg2edge = {s: tuple(int(x) for x in str(v).split("-")) for s, v in self.g.subject_objects(EM.osmEdge)}
        st = self.states(t, "em:RoadSegment")
        return {seg2edge[p]: v for p, v in st.items() if p in seg2edge}

    def road_states(self, t):
        names = {road_iri(r): r for r in road_edges}
        return {names[p]: v for p, v in self.states(t, "em:Road").items() if p in names}

    def shelter_states(self, t):
        return {str(p).split("shelter_")[-1]: v for p, v in self.states(t, "em:Shelter").items()}


# ================================================================== builders
def epoch(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())


def system_rows():
    rep = pd.read_csv(OUT / "reports.csv")
    rows = []
    for i, r in rep.iterrows():
        base = {"id": f"r{i}", "t": int(r.ts), "end": int(r.ts), "certainty": r.certainty if isinstance(r.certainty, str) else "stated",
                "cause": r.cause, "direction": r.direction if isinstance(r.direction, str) else None}
        if r.kind == "shelter":
            rows.append({**base, "kind": "shelter", "place": r.shelter, "status": r.status, "edges": set()})
        elif r.status == "AreaLift":
            rows.append({**base, "kind": "lift"})
        else:
            edges, _ = locate(r.road, r.get("from"), r.get("to"), r.get("at"), r.direction)
            rows.append({**base, "kind": "road", "place": r.road, "status": r.status, "edges": edges})
    return rows


def gold_rows():
    gold = pd.read_csv(OUT / "gold-annotation.csv")
    gold = gold[(gold.scoring == "scored") & gold.status.notna()]
    rows = []
    for _, r in gold.iterrows():
        a, b = r.report_interval_utc.split("/")
        t0, t1 = epoch(a), epoch(b)
        end = t0 if r.time_precision == "minute" else t1
        base = {"id": r["ann_id"].replace(".", "_"), "t": t0, "end": end, "certainty": r.certainty,
                "cause": "fire", "direction": r.direction if isinstance(r.direction, str) else None}
        if r.status == "AreaLift":
            rows.append({**base, "kind": "lift"})
        elif r.category == "shelter":
            rows.append({**base, "kind": "shelter", "place": r.entity, "status": r.status, "edges": set()})
        else:
            edges, _ = locate(r["entity"], r["from"], r["to"], r["at"], r["direction"])
            rows.append({**base, "kind": "road", "place": r.entity, "status": r.status, "edges": edges})
    return rows


def build(name, rows, engine="sparql"):
    kg = KG(name)
    for row in rows:
        kg.add(row)
    return kg.run_rules(engine)


def check_engines(rows):
    """The set-at-a-time executor must derive exactly what pyshacl derives."""
    a, b = build("chk", rows, "sparql"), build("chk", rows, "pyshacl")
    from rdflib import BNode
    def ground(g):   # blank nodes (OWL list axioms) are named differently in each parse
        return {t for t in g.triples((None, None, None)) if not any(isinstance(x, BNode) for x in t)}
    sa, sb = ground(a.g), ground(b.g)
    return {"sparql_engine_triples": len(sa), "pyshacl_triples": len(sb),
            "only_sparql": len(sa - sb), "only_pyshacl": len(sb - sa),
            "sparql_seconds": a.rule_seconds, "pyshacl_seconds": b.rule_seconds}


# ================================================================== check vs procedural
def python_states(rows, t):
    reps = [{"ts": r["end"], "edges": r.get("edges", set()), "status": r["status"] if r["kind"] != "lift" else "AreaLift",
             "certainty": r["certainty"] if r["certainty"] in ("stated", "hedged", "inferred") else "stated",
             "cause": r["cause"] if isinstance(r["cause"], str) else "unknown"}
            for r in rows if r["kind"] in ("road", "lift") and (r["kind"] == "lift" or r["status"] in ROAD_STATUS)]
    st = resolve_states(reps, t)
    return {e: ("Open" if s == "OpenInferred" else s) for e, (s, _) in st.items()}


SNAPS = ["2017-12-07T21:00", "2017-12-08T00:00", "2017-12-08T06:00", "2017-12-08T18:00",
         "2017-12-09T18:00", "2017-12-11T18:00"]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    summary = {"engine_check_reference": check_engines(gold_rows())}
    print(summary, flush=True)
    for name, rows in (("system", system_rows()), ("reference", gold_rows())):
        kg = build(name, rows)
        print(name, "built", kg.n_obs, "observations, rules", kg.rule_seconds, "s", flush=True)
        v = kg.validate()
        print(name, "validated", flush=True)
        same, diff, examples = 0, 0, []
        for snap in SNAPS:
            t = epoch(snap)
            k, p = kg.edge_states(t), python_states(rows, t)
            for e in set(k) | set(p):
                a, b = k.get(e, (None,))[0], p.get(e)
                if a == b:
                    same += 1
                else:
                    diff += 1
                    if len(examples) < 5:
                        examples.append({"snap": snap, "edge": str(e), "kg": a, "python": b})
        summary[name] = {
            "observations": kg.n_obs, "skipped": kg.skipped,
            "triples_after_rules": len(kg.g), "triples_derived": kg.derived, "rule_seconds": kg.rule_seconds,
            "directlySupersedes": len(set(kg.g.triples((None, EM.directlySupersedes, None)))),
            "validUntil": len(set(kg.g.triples((None, EM.validUntil, None)))),
            "lift_derived_observations": len(set(kg.g.subjects(EM.certainty, EM.LiftInferred))),
            "shacl_violations": v,
            "edge_states_kg_vs_python": {"agree": same, "differ": diff, "examples": examples},
        }
        if name == "system":
            kg.g.serialize(OUT / "kg-v2-system.ttl", format="turtle")
    (OUT / "kg-v2-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=1))
