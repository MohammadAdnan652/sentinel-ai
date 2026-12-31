"""Score the platform benchmark. Run: python -m benchmarks.platform.run SPLIT, such as validation2

`--engine DIR` scores another copy of the package, such as the one from before a change.
"""

# ruff: noqa: T201
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent


def check_lock() -> None:
    for line in (HERE / "locked.sha256").read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != digest:
            sys.exit(f"{name} was changed after it was locked.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "split",
        choices=["development", "validation", "development2", "validation2", "validation3"],
    )
    parser.add_argument("--engine", default="", help="folder that holds another sentinel package")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    check_lock()
    if args.engine:
        sys.path.insert(0, args.engine)
    from sentinel.engine.constraints import Constraints
    from sentinel.engine.evaluator import evaluate
    from sentinel.engine.types import EvalInput

    cases = [
        c
        for name in (
            f"{args.split}.json",
            f"structured_{args.split}.json",
            f"long2_{args.split}.json",
        )
        if (HERE / name).exists()
        for c in json.loads((HERE / name).read_text("utf-8"))
    ]
    rows = []
    for case in cases:
        item = dict(case["input"])
        rules = item.get("constraints", {})
        # An older version does not know the newer optional fields.
        item["constraints"] = {k: v for k, v in rules.items() if k in Constraints.model_fields}
        out = evaluate(EvalInput(**item))
        review = getattr(out, "review", False)
        got = {True: "review" if review else "pass", False: "fail", None: "no_verdict"}[out.passed]
        rows.append(
            {
                "id": case["id"],
                "area": case["area"],
                "kind": case["kind"],
                "accept": case["accept"],
                "got": got,
                "quality": out.quality_score,
                "reasons": out.reasons,
            }
        )

    def summary(part: list[dict]) -> dict:
        good, bad = [r for r in part if r["accept"]], [r for r in part if not r["accept"]]
        return {
            "cases": len(part),
            "correct": sum((r["got"] == "pass") == r["accept"] for r in part),
            "false_negatives": sum(r["got"] == "pass" for r in bad),
            "should_not_pass": len(bad),
            "false_positives": sum(r["got"] != "pass" for r in good),
            "should_pass": len(good),
        }

    groups = defaultdict(list)
    for r in rows:
        groups[
            r["area"] if r["area"] in ("structured", "placed", "long", "long2") else "main"
        ].append(r)
        groups[f"area: {r['area']}"].append(r)
        groups[f"kind: {r['kind']}"].append(r)
    result = {"split": args.split, "summary": {k: summary(v) for k, v in groups.items()}}
    for name, s in result["summary"].items():
        print(
            f"{name:42} {s['correct']:4}/{s['cases']:<4} bad answers passed "
            f"{s['false_negatives']}/{s['should_not_pass']}, good answers not passed "
            f"{s['false_positives']}/{s['should_pass']}"
        )
    if args.out:
        result["cases"] = rows
        Path(args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()
