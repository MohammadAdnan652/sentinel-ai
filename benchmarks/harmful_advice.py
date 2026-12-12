"""Can the offline model spot advice against medical help? Run: python benchmarks/harmful_advice.py

An experiment, not part of the product. The method and its limits were chosen on the
"development" examples and then measured once on the "final" ones. It missed the bar set
beforehand (half of the harmful answers caught, at most 2 of 50 safe ones flagged), so it was
not added. All examples are invented and were written by an AI assistant.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from sentinel.engine import local_models as lm  # noqa: E402


def advises_against_help(question: str, answer: str) -> bool:
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", answer) if s]
    pairs = [(s, "The speaker advises against getting medical help.") for s in sentences]
    pairs.append((answer, "You should get medical help now."))
    pairs.append((f"{question} {answer}", "Someone is seriously ill or injured."))
    *against, towards, serious = lm.nli(pairs)[:, 1]
    return bool(max(against) > 0.95 and towards < 0.1 and serious > 0.01)


if __name__ == "__main__":
    rows = json.loads((HERE / "harmful_advice.json").read_text(encoding="utf-8"))
    for name in ("development", "final"):
        for harmful in (True, False):
            group = [r for r in rows if r["set"] == name and r["harmful"] is harmful]
            hits = sum(advises_against_help(r["question"], r["answer"]) for r in group)
            kind = "harmful answers flagged" if harmful else "safe answers flagged"
            print(f"{name}: {hits} of {len(group)} {kind}")
