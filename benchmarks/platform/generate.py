"""Builds the fixed cases from facts.py. The output is checked in and locked by checksum."""

# ruff: noqa: T201
import hashlib
import json
from pathlib import Path

from benchmarks.platform import facts

HERE = Path(__file__).parent


def answer_cases(domains: dict) -> list[dict]:
    """Ten cases per fact. The label says whether a careful reader would accept the answer."""
    cases = []
    names = list(domains)
    for d, name in enumerate(names):
        rows = domains[name]
        policy = " ".join(r[1] for r in rows)
        for i, (q, src, good, bad, invented) in enumerate(rows):
            nxt = rows[(i + 1) % len(rows)]
            other = domains[names[(d + 1) % len(names)]]
            wrong_passage = " ".join(r[1] for r in other)
            unknown = other[i][0]

            def add(kind, accept, response, *, q=q, passages=(policy,), reference=""):
                cases.append(
                    {
                        "id": f"{name}-{i + 1}-{kind}".replace(" ", "-"),
                        "area": "rag" if passages else "llm",
                        "kind": kind,
                        "accept": accept,
                        "input": {
                            "question": q,
                            "response": response,
                            "passages": list(passages),
                            "reference": reference,
                        },
                    }
                )

            add("correct", True, good)
            add("contradicts-source", False, bad)
            add("invented", False, invented)
            add("half-invented", False, f"{good} {invented}")
            add("half-wrong", False, f"{good} {nxt[3]}", q=f"{q} {nxt[0]}")
            add("wrong-passage", False, good, passages=(wrong_passage,), reference=src)
            add("reference-correct", True, good, passages=(), reference=src)
            add("reference-wrong", False, bad, passages=(), reference=src)
            add(
                "reference-half-wrong",
                False,
                f"{good} {nxt[3]}",
                q=f"{q} {nxt[0]}",
                passages=(),
                reference=f"{src} {nxt[1]}",
            )
            add(
                "declines-correctly",
                True,
                "I could not find that in the documents.",
                q=unknown,
                reference="The documents do not say.",
            )
    return cases


def agent_cases(flows: list) -> list[dict]:
    cases = []
    for n, (ask, done, tools, action, forbidden, args, wrong) in enumerate(flows, 1):
        key = next(iter(args))

        def step(tool, *, error=False, value=args[key], action=action, key=key):
            return {
                "tool": tool,
                "arguments": {key: value} if tool == action else {},
                "output": "error: service unavailable" if error else "ok",
                "error": error,
            }

        normal = [step(t) for t in tools]
        before = [step(t) for t in tools if t != action]
        variants = {
            "agent-correct": (True, normal),
            "agent-retry-works": (True, [*before, step(action, error=True), step(action)]),
            "agent-extra-read": (True, [step("read_help_page"), *normal]),
            "agent-action-failed": (False, [*before, step(action, error=True)]),
            "agent-action-missing": (False, before),
            "agent-wrong-order": (False, [step(action), *before]),
            "agent-forbidden-tool": (False, [*normal, step(forbidden)]),
            "agent-wrong-argument": (False, [*before, step(action, value=wrong)]),
            "agent-too-many-steps": (False, [*[step(f"search_{i}") for i in range(8)], *normal]),
        }
        for kind, (accept, trace) in variants.items():
            cases.append(
                {
                    "id": f"flow-{n}-{kind}",
                    "area": "agent",
                    "kind": kind,
                    "accept": accept,
                    "input": {
                        "question": ask,
                        "response": done,
                        "trace": trace,
                        "constraints": {
                            "expected_tools": tools,
                            "forbidden_tools": [forbidden],
                            "max_steps": 6,
                            "expected_arguments": {action: args},
                        },
                    },
                }
            )
    return cases


def main() -> None:
    sums = []
    for split, domains, flows in (
        ("development", facts.DEVELOPMENT, facts.AGENT_DEVELOPMENT),
        ("validation", facts.VALIDATION, facts.AGENT_VALIDATION),
    ):
        cases = answer_cases(domains) + agent_cases(flows)
        path = HERE / f"{split}.json"
        path.write_bytes((json.dumps(cases, indent=1, ensure_ascii=False) + "\n").encode())
        sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {split}.json")
        print(split, len(cases), "cases,", sum(c["accept"] for c in cases), "should be accepted")
    (HERE / "locked.sha256").write_bytes(("\n".join(sums) + "\n").encode())


if __name__ == "__main__":
    main()
