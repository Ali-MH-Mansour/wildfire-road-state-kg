"""Compares the files a run has written into experiments/ with published/.

Message texts are absent from published/, so text columns and removed strings are skipped, and so are
running times. Run from the repository folder after the scripts: python compare.py"""
import csv, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent; MARK = "[message text removed]"; bad = 0


def differ(a, b, path=""):
    """a published, b new: the paths where they differ."""
    if a == MARK or "second" in path.rsplit("/", 1)[-1].lower(): return []
    if isinstance(a, dict) and isinstance(b, dict):
        if MARK in a: return [] if len(a) <= len(b) + 1 else [path]
        return [path + "/" + k for k in a.keys() ^ b.keys()] + [p for k in a.keys() & b.keys() for p in differ(a[k], b[k], f"{path}/{k}")]
    if isinstance(a, list) and isinstance(b, list):
        return [path + " length"] if len(a) != len(b) else [p for i, (x, y) in enumerate(zip(a, b)) for p in differ(x, y, f"{path}/{i}")]
    if isinstance(a, float) and isinstance(b, (int, float)): return [] if abs(a - b) < 1e-9 else [path]
    return [] if a == b else [path]


for p in sorted((ROOT / "published").iterdir()):
    q = ROOT / "experiments" / p.name
    if not q.exists(): print("not run ", p.name); continue
    if p.suffix == ".csv":
        x, y = (list(csv.DictReader(open(f, encoding="utf-8"))) for f in (p, q))
        d = ["rows"] if len(x) != len(y) else [f"row {i} {c}" for i, (r, s) in enumerate(zip(x, y)) for c in r if c != "stream_id" and r[c] != s[c]]
    else: d = differ(json.loads(p.read_text(encoding="utf-8")), json.loads(q.read_text(encoding="utf-8")))
    bad += bool(d); print("DIFFERS " if d else "same    ", p.name, d[:4] if d else "")
print("files that differ:", bad)
