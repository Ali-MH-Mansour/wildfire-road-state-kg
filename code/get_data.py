"""Downloads the message texts used by the experiments into ../data/crisisfacts/.

The texts are not part of this repository; see "Data" in README.md."""
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# Public evaluation files of the TREC CrisisFACTS track (github.com/crisisfacts/utilities):
# a baseline run whose rows are timestamped sentences from the event streams.
CF = "https://raw.githubusercontent.com/crisisfacts/utilities/main/03-Evaluation/"
CF_FILES = {
    "baseline-run1-2022.json.gz": "2022/01-AutoEvaluation/submissions.extractive/baseline.run1.json.gz",
}
(DATA / "crisisfacts").mkdir(parents=True, exist_ok=True)
for name, rel in CF_FILES.items():
    dst = DATA / "crisisfacts" / name
    if not dst.exists():
        urllib.request.urlretrieve(CF + rel, dst)
    print(dst, dst.stat().st_size)
