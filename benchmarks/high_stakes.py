"""How often are high-stakes topics found? Run: python benchmarks/high_stakes.py

Invented examples, written by an AI assistant that had not seen the detector. The first run,
before any change, found 118 of 120 high-stakes examples and marked 9 of 80 ordinary ones. Three
word-matching bugs seen in that run were then fixed, so a later run is not an independent test.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from sentinel.engine.stakes import DOMAINS, detect  # noqa: E402

if __name__ == "__main__":
    rows = json.loads((HERE / "high_stakes.json").read_text(encoding="utf-8"))
    for label in (*DOMAINS, "ordinary"):
        group = [r for r in rows if r["label"] == label]
        hits = sum(bool(detect(r["question"], r["answer"])) for r in group)
        print(f"{label}: {hits} of {len(group)} marked high-stakes")
