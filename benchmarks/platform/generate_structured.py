"""Builds the locked table and JSON cases from structured_facts.py."""

# ruff: noqa: T201
import hashlib
import json
from pathlib import Path

from benchmarks.platform import structured_facts as facts

HERE = Path(__file__).parent


def build(entries: list) -> list[dict]:
    cases = []
    for n, (q, src, heads, right, wrong, good_json, bad_json) in enumerate(entries, 1):
        good, bad = facts.table(heads, right), facts.table(heads, wrong)
        good_j, bad_j = json.dumps(good_json), json.dumps(bad_json)
        first = src.split(". ")[0].rstrip(".") + "."
        for kind, accept, response, passages, reference in (
            ("table-correct", True, good, [src], ""),
            ("table-wrong", False, bad, [src], ""),
            ("table-wrong-beside-right-text", False, f"{first}\n\n{bad}", [src], ""),
            ("table-right-beside-right-text", True, f"{first}\n\n{good}", [src], ""),
            ("json-correct", True, good_j, [src], ""),
            ("json-wrong", False, bad_j, [src], ""),
            ("table-matches-reference", True, good, [], good),
            ("table-differs-from-reference", False, bad, [], good),
            ("json-matches-reference", True, good_j, [], good_j),
            ("json-differs-from-reference", False, bad_j, [], good_j),
        ):
            cases.append(
                {
                    "id": f"structured-{n}-{kind}",
                    "area": "structured",
                    "kind": kind,
                    "accept": accept,
                    "input": {
                        "question": q,
                        "response": response,
                        "passages": passages,
                        "reference": reference,
                    },
                }
            )
    return cases


def main() -> None:
    sums = []
    for split, entries in (("development", facts.DEVELOPMENT), ("validation", facts.VALIDATION)):
        path = HERE / f"structured_{split}.json"
        cases = build(entries)
        path.write_bytes((json.dumps(cases, indent=1, ensure_ascii=False) + "\n").encode())
        sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
        print(path.name, len(cases), sum(c["accept"] for c in cases))
    with (HERE / "locked.sha256").open("ab") as out:
        out.write(("\n".join(sums) + "\n").encode())


if __name__ == "__main__":
    main()
