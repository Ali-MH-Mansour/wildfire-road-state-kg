"""Figures of the article, black and white, drawn by matplotlib from fixed coordinates and repo data.

fig1 architecture, fig2 ontology, fig3 study area with closed segments at one snapshot, fig4 certainty test.
Run: python3 figures.py [1 2 3 4]      Output: ../figures/figN-*.png (600 dpi) and .svg
"""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

HERE = Path(__file__).resolve().parent.parent
FIG = HERE / "figures"; FIG.mkdir(exist_ok=True)
CODE = HERE / "code"
sys.dont_write_bytecode = True
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 8, "svg.fonttype": "none"})
W = 4.25   # inches, text width of the A5 page (108 mm)


def save(f, name):
    f.savefig(FIG / f"{name}.png", dpi=600); f.savefig(FIG / f"{name}.svg"); plt.close(f)


def canvas(h):
    f = plt.figure(figsize=(W, h)); a = f.add_axes([0, 0, 1, 1]); a.set_xlim(0, W); a.set_ylim(0, h); a.axis("off")
    return f, a


def box(a, x, y, w, h, text, fill="white", ls="-", size=8, bold=False):
    a.add_patch(Rectangle((x, y), w, h, fc=fill, ec="black", lw=0.8, ls=ls))
    a.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, weight="bold" if bold else "normal", linespacing=1.15)


def arrow(a, p, q, ls="-", head="-|>", lw=0.8, fill="black"):
    a.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle=head + ",head_width=0.16,head_length=0.32" if head == "-|>" else head,
               lw=lw, ls=ls, color="black", fc=fill, shrinkA=0, shrinkB=0))


def fig1():
    f, a = canvas(4.35)
    mx, mw, h = 1.12, 2.0, 0.42
    ys = [3.86, 3.26, 2.66, 1.70, 1.10, 0.50]
    main = ["Crisis text stream\n(tweets, news, Reddit posts)", "Rule-based extraction\nof road and shelter reports",
            "Location on directed\nOSM road segments", "SHACL validation\n(closed world)",
            "SPARQL state query\nat time $t$", "Shelter choice and route\non the updated network"]
    for y, t in zip(ys, main):
        box(a, mx, y, mw, h, t)
    # knowledge graph block
    box(a, 0.10, 2.20, 4.05, 0.36, "", fill="0.90")
    a.text(2.125, 2.38, "RDF knowledge graph:  reports  →  rules 1–3 (SHACL-AF)  →  validity intervals",
           ha="center", va="center", fontsize=7.6)
    for y0, y1 in ((ys[0], ys[1] + h), (ys[1], ys[2] + h), (ys[2], 2.56), (2.20, ys[3] + h), (ys[3], ys[4] + h), (ys[4], ys[5] + h)):
        arrow(a, (mx + mw / 2, y0), (mx + mw / 2, y1))
    box(a, 0.08, 2.96, 0.80, 0.42, "OSM names\n(gazetteer)", ls="--", size=7.5)
    arrow(a, (0.88, 3.30), (mx, 3.40), ls="-"); arrow(a, (0.88, 3.04), (mx, 2.90), ls="-")
    box(a, 3.36, 3.26, 0.80, 0.42, "EM ontology\n(OWL)", ls="--", size=7.5)
    arrow(a, (3.76, 3.26), (3.76, 2.56))
    box(a, 3.36, 3.86, 0.80, 0.42, "OWL 2 RL\noffline check", ls="--", size=7.5)
    arrow(a, (3.76, 3.86), (3.76, 3.68))
    box(a, 0.08, 1.70, 0.80, 0.42, "Violation\nreport", ls="--", size=7.5)
    arrow(a, (mx, 1.91), (0.88, 1.91))
    box(a, 3.36, 0.50, 0.80, 0.42, "OSM road\nnetwork", ls="--", size=7.5)
    arrow(a, (3.36, 0.71), (mx + mw, 0.71))
    a.text(2.125, 0.18, "Solid boxes: processing steps at run time. Dashed boxes: inputs, offline steps and side outputs.",
           ha="center", va="center", fontsize=7)
    save(f, "fig1-architecture")


def fig2():
    f, a = canvas(3.75)
    h = 0.30
    def c(x, y, w, t, **k): box(a, x, y, w, h, t, size=7.6, **k)
    def lab(x, y, t, ha="center"): a.text(x, y, t, ha=ha, va="center", fontsize=7.2, style="italic", bbox=dict(fc="white", ec="none", pad=0.6))
    # centre
    c(1.62, 2.05, 1.05, "Observation", fill="0.88", bold=True)
    c(0.10, 2.05, 0.80, "Report", fill="0.88", bold=True)
    c(0.10, 3.10, 0.80, "Source")
    c(0.10, 1.15, 0.80, "AreaLiftReport")
    c(0.10, 0.25, 0.80, "Hazard")
    c(1.28, 1.15, 0.86, "RoadObservation"); c(2.24, 1.15, 0.92, "ShelterObservation")
    c(3.36, 3.10, 0.80, "Status", fill="0.88", bold=True)
    c(3.36, 2.57, 0.80, "CertaintyLevel")
    c(3.36, 2.05, 0.80, "Place", fill="0.88", bold=True)
    c(3.36, 1.15, 0.80, "Shelter"); c(3.36, 0.70, 0.80, "Road"); c(3.36, 0.25, 0.80, "RoadSegment"); c(1.75, 0.25, 0.80, "Area")
    # properties
    arrow(a, (0.90, 2.20), (1.62, 2.20)); lab(1.26, 2.30, "hasObservation")
    arrow(a, (0.50, 2.35), (0.50, 3.10)); lab(0.50, 2.72, "hasSource")
    arrow(a, (2.67, 2.20), (3.36, 2.20)); lab(3.01, 2.20, "about")
    arrow(a, (2.60, 2.35), (3.36, 2.70)); lab(2.98, 2.53, "certainty")
    arrow(a, (2.40, 2.35), (3.36, 3.22)); lab(2.80, 2.80, "status")
    arrow(a, (0.40, 1.15), (0.40, 0.55)); lab(0.46, 0.85, "liftsClosuresOf")
    arrow(a, (0.90, 1.22), (1.85, 0.55)); lab(1.34, 0.90, "liftArea")
    # supersedes loop
    a.plot([1.75, 1.75, 2.15], [2.35, 2.62, 2.62], color="black", lw=0.8); arrow(a, (2.15, 2.62), (2.15, 2.35))
    lab(1.88, 2.74, "directlySupersedes")
    a.text(1.12, 3.42, "data: intervalEnd, validUntil", fontsize=7.2, style="italic", va="center")
    a.plot([1.68, 1.68], [3.34, 2.35], color="black", lw=0.5, ls=":")
    # subclasses (open heads)
    def sub(p, q): arrow(a, p, q, ls="--", fill="white")
    sub((0.62, 1.45), (0.62, 2.05)); sub((1.75, 1.45), (1.95, 2.05)); sub((2.62, 1.45), (2.35, 2.05))
    sub((3.60, 1.45), (3.60, 2.05))
    a.plot([4.20, 4.20, 4.16], [0.40, 1.80, 1.80], color="black", lw=0.8, ls="--")
    a.plot([4.16, 4.20], [0.40, 0.40], color="black", lw=0.8, ls="--"); a.plot([4.16, 4.20], [0.85, 0.85], color="black", lw=0.8, ls="--")
    a.plot([4.16, 4.00], [1.80, 1.80], color="black", lw=0.8, ls="--"); sub((4.00, 1.80), (4.00, 2.05))
    arrow(a, (3.60, 0.55), (3.60, 0.70)); lab(3.20, 0.62, "partOfRoad")
    arrow(a, (3.36, 0.36), (2.55, 0.36)); lab(2.95, 0.36, "withinArea")
    a.text(2.125, 0.09, "Solid arrow: property (domain to range). Dashed arrow with white head: subclass.", ha="center", va="center", fontsize=7)
    save(f, "fig2-ontology")


def fig3():
    import json
    sys.path.insert(0, str(CODE))
    import pandas as pd
    from datetime import datetime, timezone
    from matplotlib.collections import LineCollection
    sys.path.insert(0, str(HERE / "experiments"))
    import lilac_rules as RL, carriageway
    carriageway.install(RL)
    G, ROOT, locate, resolve_states = RL.G, RL.ROOT, RL.locate, RL.resolve_states
    ep = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
    T = ep("2017-12-08T18:00")
    rep = pd.read_csv(HERE / "experiments/reports-lilac-v2.csv"); rep = rep[rep.kind == "road"]
    gold = pd.read_csv(ROOT / "results/lilac/gold-annotation.csv")
    gold = gold[(gold.scoring == "scored") & gold.status.notna() & gold.category.isin(["road", "out_of_area"]) & gold.eval_scope.str.contains("hour")]
    S = []
    for _, r in rep.iterrows():
        if r.ts <= T:
            S.append(dict(ts=r.ts, edges=locate(r.road, r["from"], r["to"], r["at"], r.direction)[0], status=r.status, certainty=r.certainty, cause=r.cause))
    R = []
    for _, r in gold.iterrows():
        a, b = (ep(x) for x in r.report_interval_utc.split("/"))
        R.append(dict(ts=a if r.time_precision == "minute" else b, edges=locate(r.entity, r["from"], r["to"], r["at"], r.direction)[0], status=r.status, certainty=r.certainty, cause="fire"))
    for X in (S, R): X.sort(key=lambda r: r["status"] != "AreaLift")   # at equal times a lift goes first, as in rule 1
    closed = lambda X: {e for e, (s, _) in resolve_states(X, T).items() if s == "Closed"}
    sc, rc = closed(S), closed(R)
    def line(e):
        d = G.edges[e]
        if "geometry" in d: return list(d["geometry"].coords)
        return [(G.nodes[n]["x"], G.nodes[n]["y"]) for n in e[:2]]
    big = {"motorway", "trunk", "primary", "secondary"}
    hw = lambda d: set(d["highway"] if isinstance(d["highway"], list) else [d["highway"]])
    minor, major = [], []
    for *e, d in G.edges(keys=True, data=True):
        (major if hw(d) & big else minor).append(line(tuple(e)))
    f = plt.figure(figsize=(W, 3.75)); ax = f.add_axes([0.005, 0.12, 0.99, 0.875])
    ax.add_collection(LineCollection(minor, colors="0.86", lw=0.25)); ax.add_collection(LineCollection(major, colors="0.72", lw=0.6))
    ax.add_collection(LineCollection([line(e) for e in rc], colors="0.60", lw=4.2, label="closed in the reference labels"))
    ax.add_collection(LineCollection([line(e) for e in sc], colors="black", lw=1.1, label="closed in the knowledge graph"))
    geo = json.loads((ROOT / "data/geocode-cache.json").read_text(encoding="utf-8"))
    P = {"Oceanside High School": (4, -9), "Palomar College": (5, -2), "Fallbrook High School": (-76, -3), "Pala Casino": (-12, 6), "Bonsall": (-31, 4), "Fallbrook": (4, 4)}
    for k, off in P.items():
        g = next(v for q, v in geo.items() if q.startswith(k + ","))
        town = k in ("Bonsall", "Fallbrook")
        ax.plot(g["lon"], g["lat"], "o" if town else "^", ms=5, mfc="white" if town else "black", mec="black", mew=0.9, zorder=5)
        ax.annotate(k, (g["lon"], g["lat"]), xytext=off, textcoords="offset points", fontsize=7.4, zorder=6, bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.4))
    ax.plot([], [], "^", color="black", ms=5, label="shelter"); ax.plot([], [], "o", mfc="white", mec="black", ms=5, label="settlement")
    ax.autoscale(); ax.set_aspect(1 / 0.835); ax.set_xticks([]); ax.set_yticks([])
    y0, y1 = ax.get_ylim(); x0, x1 = ax.get_xlim()
    km = 5 / 93.1; xs = x0 + 0.03 * (x1 - x0); ya = y0 + 0.04 * (y1 - y0)
    ax.plot([xs, xs + km], [ya, ya], color="black", lw=1.6); ax.text(xs + km / 2, ya + 0.012 * (y1 - y0), "5 km", ha="center", fontsize=7.2)
    f.legend(loc="lower center", ncol=4, fontsize=6.6, frameon=False, handlelength=1.6, columnspacing=0.9, bbox_to_anchor=(0.5, 0.03))
    f.text(0.5, 0.012, "Road data © OpenStreetMap contributors, ODbL", ha="center", fontsize=6.4)
    print("closed: system", len(sc), "reference", len(rc), "both", len(sc & rc))
    save(f, "fig3-map")


def fig4():
    """Controlled test of the certainty order: balanced accuracy against the share of true hedged messages."""
    import json
    c = json.loads((HERE / "experiments/experiments.json").read_text(encoding="utf-8"))["certainty"]["results"]
    q = [0.0, .25, .5, .75, 1.0]
    f = plt.figure(figsize=(W, 2.3)); ax = f.add_axes([0.13, 0.19, 0.84, 0.76])
    for key, ls, mk, fc, lab in (("order", "-", "o", "black", "with the certainty condition"), ("latest", "--", "s", "white", "latest report prevails")):
        z = [c[f"q={x} {key}"] for x in q]; y = [v["mean"] for v in z]
        dx = -0.006 if key == "order" else 0.006
        ax.errorbar([x + dx for x in q], y, yerr=[[a - v["min"] for a, v in zip(y, z)], [v["max"] - a for a, v in zip(y, z)]], color="black", ls=ls, marker=mk, mfc=fc, ms=4.5, lw=1, elinewidth=0.6, capsize=2, label=lab)
    ax.axhline(0.5, color="0.6", lw=0.6, ls=":"); ax.set_ylim(0.15, 1.02); ax.set_xticks(q); ax.set_xticklabels(["0", "25", "50", "75", "100"])
    ax.set_xlabel("Share of true messages among the added hedged ones, %"); ax.set_ylabel("Balanced accuracy"); ax.legend(frameon=False, loc="lower right", fontsize=7.6)
    for k in ("top", "right"): ax.spines[k].set_visible(False)
    save(f, "fig4-certainty")


for k in (sys.argv[1:] or ["1", "2", "3", "4"]):
    globals()["fig" + k]()
