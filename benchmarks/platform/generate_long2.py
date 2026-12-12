"""Long answers again, with a specific question. See "Second long-answer set" in PROTOCOL.md."""

# ruff: noqa: T201
import hashlib
import json
from pathlib import Path

from benchmarks.platform.facts2 import VALIDATION_2
from benchmarks.platform.generate2 import ROUND_1, long_cases

HERE = Path(__file__).parent


def main() -> None:
    sums = []
    for split, domains in (("development2", ROUND_1), ("validation2", VALIDATION_2)):
        rows = [r for part in domains.values() for r in part]
        cases = long_cases(domains)
        for case in cases:
            number = int(case["id"].split("-")[1])
            case["id"] = case["id"].replace("long-", "long2-", 1)
            case["area"] = "long2"
            # The answer starts with this fact, so the question is clearly answered.
            case["input"]["question"] = rows[(number - 1) * 3][0]
        path = HERE / f"long2_{split}.json"
        path.write_bytes((json.dumps(cases, indent=1, ensure_ascii=False) + "\n").encode())
        sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
        print(path.name, len(cases))
    with (HERE / "locked.sha256").open("ab") as out:
        out.write(("\n".join(sums) + "\n").encode())


if __name__ == "__main__":
    main()
