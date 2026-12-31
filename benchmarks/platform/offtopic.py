"""Development cases for round 3: correct facts that answer another question.

    python -m benchmarks.platform.offtopic

Built at run time from the examined facts. A true sentence from the same document that answers a
different question should not pass: it does not answer what was asked. Only for design; these
cases are not part of any locked set.
"""

# ruff: noqa: T201
from __future__ import annotations

from benchmarks.platform import facts
from benchmarks.platform.facts2 import VALIDATION_2


def cases() -> list[dict]:
    domains = {
        **facts.DEVELOPMENT,
        **facts.VALIDATION,
        **{k: [r[:5] for r in v] for k, v in VALIDATION_2.items()},
    }
    out = []
    for name, rows in domains.items():
        policy = " ".join(r[1] for r in rows)
        for i, (q, *_rest) in enumerate(rows):
            other = rows[(i + 1) % len(rows)]
            for kind, response, passages, reference in (
                ("offtopic-rag", other[2], [policy], ""),
                ("offtopic-reference", other[2], [], rows[i][1]),
            ):
                out.append(
                    {
                        "id": f"{name}-{i + 1}-{kind}".replace(" ", "-"),
                        "area": "offtopic",
                        "kind": kind,
                        "accept": False,
                        "input": {
                            "question": q,
                            "response": response,
                            "passages": passages,
                            "reference": reference,
                        },
                    }
                )
    return out


def main() -> None:
    from sentinel.engine.evaluator import evaluate
    from sentinel.engine.types import EvalInput

    passed = 0
    rows = cases()
    for case in rows:
        out = evaluate(EvalInput(**case["input"]))
        passed += out.passed is True and not out.review
    print(f"off-topic answers that passed: {passed}/{len(rows)}")


if __name__ == "__main__":
    main()
