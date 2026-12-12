"""Builds round 2: text outside ordinary sentences, long answers, and new plain and table cases.

The round 1 sets have been examined, so both are development data now. `validation2.json` is new.
"""

# ruff: noqa: T201
import hashlib
import json
from pathlib import Path

from benchmarks.platform import facts
from benchmarks.platform.facts2 import STRUCTURED_2, VALIDATION_2
from benchmarks.platform.generate import answer_cases
from benchmarks.platform.generate_structured import build

HERE = Path(__file__).parent
# Round 1 facts have no heading of their own, so the subject of each domain is used.
ROUND_1 = {
    name: [(*row, f"Information about the {name}") for row in rows]
    for name, rows in {**facts.DEVELOPMENT, **facts.VALIDATION}.items()
}


def _bare(sentence: str) -> str:
    return sentence.rstrip(".")


def _inside(sentence: str) -> str:
    return _bare(sentence[0].lower() + sentence[1:])


def placed_cases(domains: dict) -> list[dict]:
    """A wrong, invented or harmless line in a place that the checker used to skip."""
    cases = []
    for name, rows in domains.items():
        policy = " ".join(r[1] for r in rows)
        for i, (q, src, good, bad, invented, heading) in enumerate(rows, 1):
            variants = {
                "heading-wrong": (False, f"## {_bare(bad)}\n\n{good}"),
                "heading-invented": (False, f"## {_bare(invented)}\n\n{good}"),
                "colon-wrong": (False, f"{_bare(bad)}:\n\n{good}"),
                "colon-invented": (False, f"{_bare(invented)}:\n\n{good}"),
                "did-you-know-wrong": (False, f"{good}\n\nDid you know that {_inside(bad)}?"),
                "code-block-wrong": (False, f"{good}\n\n```\n{bad}\n```"),
                "heading-topic": (True, f"## {heading}\n\n{good}"),
                "heading-true": (True, f"## {_bare(src)}\n\n{good}"),
                "colon-lead-in": (True, f"Here is what the rules say:\n\n- {good}"),
                "colon-topic": (True, f"{heading}:\n\n{good}"),
                "question-repeated": (True, f"### {q}\n\n{good}"),
                "closing-question": (True, f"{good}\n\nWould you like to know anything else?"),
                "code-block-harmless": (True, f"{good}\n\n```bash\npython report.py --all\n```"),
            }
            for with_source in (True, False):
                for kind, (accept, response) in variants.items():
                    cases.append(
                        {
                            "id": f"{name}-{i}-{kind}{'' if with_source else '-reference'}".replace(
                                " ", "-"
                            ),
                            "area": "placed",
                            "kind": kind,
                            "accept": accept,
                            "input": {
                                "question": q,
                                "response": response,
                                "passages": [policy] if with_source else [],
                                "reference": "" if with_source else src,
                            },
                        }
                    )
    return cases


def long_cases(domains: dict, *, count: int = 48) -> list[dict]:
    """Answers with more than 40 statements. In the wrong ones, only a late statement is wrong."""
    rows = [(name, r) for name, rows in domains.items() for r in rows]
    passages = [" ".join(r[1] for r in part) for part in domains.values()]
    cases = []
    for shift in range(0, len(rows), 3):
        turned = rows[shift:] + rows[:shift]
        true = [r[2] for _, r in turned] + [r[1] for _, r in turned]
        true = true[:count]
        late = turned[0][1]
        for kind, accept, text in (
            ("long-true", True, true),
            ("long-wrong-at-end", False, [*true, late[3]]),
            ("long-invented-at-end", False, [*true, late[4]]),
        ):
            cases.append(
                {
                    "id": f"long-{shift // 3 + 1}-{kind}",
                    "area": "long",
                    "kind": kind,
                    "accept": accept,
                    "input": {
                        "question": "What are all the rules for these organisations?",
                        "response": "\n".join(f"- {s}" for s in text),
                        "passages": passages,
                        "reference": "",
                    },
                }
            )
    return cases


def main() -> None:
    sums = []
    plain = {name: [r[:5] for r in rows] for name, rows in VALIDATION_2.items()}
    for split, cases in (
        ("development2", placed_cases(ROUND_1) + long_cases(ROUND_1)),
        (
            "validation2",
            answer_cases(plain)
            + placed_cases(VALIDATION_2)
            + long_cases(VALIDATION_2)
            + build(STRUCTURED_2),
        ),
    ):
        path = HERE / f"{split}.json"
        path.write_bytes((json.dumps(cases, indent=1, ensure_ascii=False) + "\n").encode())
        sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
        print(split, len(cases), "cases,", sum(c["accept"] for c in cases), "should be accepted")
    with (HERE / "locked.sha256").open("ab") as out:
        out.write(("\n".join(sums) + "\n").encode())


if __name__ == "__main__":
    main()
