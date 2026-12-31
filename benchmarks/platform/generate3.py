"""Builds round 3: `validation3.json`, new cases for the change to how correct answers are held.

Written and locked on 31 December 2026, before that change. All earlier sets have been examined,
so they count as development data from here on. The case types are the same as in round 2.
"""

# ruff: noqa: T201
import hashlib
import json
from pathlib import Path

from benchmarks.platform.facts3 import STRUCTURED_3, VALIDATION_3
from benchmarks.platform.generate import answer_cases
from benchmarks.platform.generate2 import long_cases, placed_cases
from benchmarks.platform.generate_structured import build

HERE = Path(__file__).parent


def long2_cases(domains: dict) -> list[dict]:
    """Long answers that start by answering a specific question, as in generate_long2.py."""
    rows = [r for part in domains.values() for r in part]
    cases = long_cases(domains)
    for case in cases:
        number = int(case["id"].split("-")[1])
        case["id"] = case["id"].replace("long-", "long2-", 1)
        case["area"] = "long2"
        case["input"]["question"] = rows[(number - 1) * 3][0]
    return cases


def main() -> None:
    plain = {name: [r[:5] for r in rows] for name, rows in VALIDATION_3.items()}
    cases = (
        answer_cases(plain)
        + placed_cases(VALIDATION_3)
        + long_cases(VALIDATION_3)
        + long2_cases(VALIDATION_3)
        + build(STRUCTURED_3)
    )
    for case in cases:
        case["id"] = "r3-" + case["id"]
    path = HERE / "validation3.json"
    path.write_bytes((json.dumps(cases, indent=1, ensure_ascii=False) + "\n").encode())
    print(path.name, len(cases), "cases,", sum(c["accept"] for c in cases), "should be accepted")
    with (HERE / "locked.sha256").open("ab") as out:
        out.write(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n".encode())


if __name__ == "__main__":
    main()
