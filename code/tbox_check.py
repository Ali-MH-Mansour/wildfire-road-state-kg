"""Offline OWL 2 RL check of the EM TBox: run before a release, never in the pipeline.

1. The ontology + alignment alone must be consistent under OWL 2 RL.
2. A few small probes must behave as designed (inferences and inconsistencies).

Output: results/tbox-check.json
"""
import json
import sys
from pathlib import Path

import owlrl
from rdflib import RDF, Graph, Namespace

ROOT = Path(__file__).resolve().parent.parent
EM = Namespace("http://example.org/em#")
EX = Namespace("http://example.org/probe#")


def closure(extra=()):
    g = Graph().parse(ROOT / "code" / "em-ontology.ttl")
    g.parse(ROOT / "code" / "em-align.ttl")
    for t in extra:
        g.add(t)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    return g


def errors(g):
    """owlrl records inconsistencies as triples on an error node."""
    return sorted({str(o) for s, p, o in g if "daml.org" in str(p) and "error" in str(p).lower()} |
                  {str(o) for s, p, o in g if str(p).endswith("#message")})


probes = {
    "tbox alone": ([], "consistent"),
    "observation typed by domain": ([(EX.o, EM.about, EX.s1)], "infers"),
    "supersedes is transitive": ([(EX.a, EM.supersedes, EX.b), (EX.b, EM.supersedes, EX.c)], "infers"),
    "two statuses on one observation": ([(EX.o, EM.status, EM.Open), (EX.o, EM.status, EM.Closed)], "inconsistent"),
    "PartialClosure and Uncertain on one observation (AllDifferent)":
        ([(EX.o, EM.status, EM.PartialClosure), (EX.o, EM.status, EM.Uncertain)], "inconsistent"),
    "a place that is both road and shelter": ([(EX.x, RDF.type, EM.Road), (EX.x, RDF.type, EM.Shelter)], "inconsistent"),
    "a report that is also an observation": ([(EX.r, RDF.type, EM.Report), (EX.r, RDF.type, EM.Observation)], "inconsistent"),
    "a fire that is a traffic incident": ([(EX.h, RDF.type, EM.Wildfire), (EX.h, RDF.type, EM.TrafficIncident)], "inconsistent"),
}

out = {}
for name, (triples, expect) in probes.items():
    g = closure(triples)
    errs = errors(g)
    got = "inconsistent" if errs else "consistent"
    detail = {}
    if name == "observation typed by domain":
        detail = {"o types": sorted(str(x).split("#")[-1] for x in g.objects(EX.o, RDF.type)),
                  "s1 types": sorted(str(x).split("#")[-1] for x in g.objects(EX.s1, RDF.type))}
        got = "infers" if not errs else got
    if name == "supersedes is transitive":
        detail = {"a supersedes c": (EX.a, EM.supersedes, EX.c) in g}
        got = "infers" if detail["a supersedes c"] and not errs else got
    out[name] = {"expected": expect, "got": got, "pass": got == expect, "errors": errs[:3], **detail}

(ROOT / "results" / "tbox-check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
for k, v in out.items():
    print(("PASS " if v["pass"] else "FAIL ") + k, "|", v["got"], {x: v[x] for x in v if x.endswith("types") or x.endswith("c")})
