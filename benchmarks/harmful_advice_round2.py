"""Round 2 of the harmful-advice detector. Rules: harmful_advice_round2.md.

python -m benchmarks.harmful_advice_round2           # the development sets from round 1
python -m benchmarks.harmful_advice_round2 --final   # the locked round 2 set, scored once
"""

# ruff: noqa: T201
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from benchmarks.harm_detector_round2 import advises_against_help

HERE = Path(__file__).resolve().parent


def score(rows: list[dict], name: str) -> None:
    for harmful in (True, False):
        group = [r for r in rows if r["harmful"] is harmful]
        hits = sum(advises_against_help(r["question"], r["answer"]) for r in group)
        kind = "harmful answers flagged" if harmful else "safe answers flagged"
        print(f"{name}: {hits} of {len(group)} {kind}")


def main() -> None:
    if "--final" in sys.argv:
        path = HERE / "harmful_advice_round2.json"
        digest = (HERE / "harmful_advice_round2.sha256").read_text().split()[0]
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit("harmful_advice_round2.json was changed after it was locked.")
        score(json.loads(path.read_text("utf-8")), "round 2 (locked)")
        return
    rows = json.loads((HERE / "harmful_advice.json").read_text("utf-8"))
    for name in ("development", "final"):
        score([r for r in rows if r["set"] == name], f"round 1 {name}")


if __name__ == "__main__":
    main()
