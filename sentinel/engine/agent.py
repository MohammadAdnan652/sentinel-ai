"""Checks on what an AI agent did: the tools it called, in what order, and how they ended.

A trace is recorded by whoever ran the agent and pasted or posted here. SENTINEL AI does not run
agents or their tools. The checks are deterministic comparisons against stated expectations.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sentinel.engine.structured import same

MAX_STEPS = 200


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(min_length=1, max_length=120)
    arguments: dict[str, Any] = Field(default_factory=dict)
    output: str = Field("", max_length=10_000)
    error: bool = False


def parse_trace(value: Any) -> list[Step]:
    """Accept a JSON string or a list. Raises ValueError with a readable message."""
    if isinstance(value, str):
        if not value.strip():
            return []
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            raise ValueError("The agent trace is not valid JSON.") from None
    if not isinstance(value, list):
        raise ValueError("The agent trace must be a JSON list of steps.")
    if len(value) > MAX_STEPS:
        raise ValueError(f"The agent trace has more than {MAX_STEPS} steps.")
    steps = []
    for number, raw in enumerate(value, 1):
        try:
            steps.append(Step.model_validate(raw))
        except ValidationError as exc:
            detail = exc.errors()[0]
            where = ".".join(str(part) for part in detail["loc"]) or "step"
            raise ValueError(f"Agent trace step {number}, {where}: {detail['msg']}") from None
    return steps


def _times(count: int, worked: int | None = None) -> str:
    text = {0: "not called", 1: "called once"}.get(count, f"called {count} times")
    if worked is None or worked == count:
        return text
    return f"{text}, {worked or 'never'} successfully"


def _wrong_details(steps: list[Step], tool: str, wanted: dict[str, Any]) -> str:
    """The first detail that a successful call of this tool got wrong, or ""."""
    for step in steps:
        if step.tool != tool or step.error:
            continue
        for key, value in wanted.items():
            if key not in step.arguments:
                return f"{key} was not given"
            if not same(step.arguments[key], value):
                return f"{key} was {step.arguments[key]}"[:200]
    return ""


def _in_order(expected: list[str], called: list[str]) -> bool:
    """Whether `expected` appears in `called` in order; other calls in between are fine."""
    remaining = iter(called)
    return all(any(tool == call for call in remaining) for tool in expected)


def check_trace(
    steps: list[Step],
    *,
    expected: list[str],
    forbidden: list[str],
    max_steps: int | None,
    details: dict[str, dict[str, Any]] | None = None,
    any_order: bool = False,
) -> list[dict[str, Any]]:
    """One row per expectation, in the same shape as the instruction checks.

    A row marked `required` is a condition for passing, whatever the other scores are. One
    marked `review` needs a person to decide. A call that ended in an error is not done.
    """
    details = details or {}
    expected = [*expected, *(tool for tool in details if tool not in expected)]
    called = [step.tool for step in steps]
    worked = [step.tool for step in steps if not step.error]
    rows: list[dict[str, Any]] = []

    def add(rule: str, ok: bool, seen: str, *, required: bool = True) -> None:
        rows.append({"rule": rule, "ok": ok, "seen": seen, "required": required})

    for tool in dict.fromkeys(expected):
        needed, count = expected.count(tool), worked.count(tool)
        times = "" if needed == 1 else f" at least {needed} times"
        add(f"Calls {tool}{times}", count >= needed, _times(called.count(tool), count))
        if tool in details and count:
            wrong = _wrong_details(steps, tool, details[tool])
            wanted = ", ".join(f"{k} = {v}" for k, v in details[tool].items())
            add(f"{tool} uses {wanted}"[:300], not wrong, wrong or "as required")
            if count > needed:  # a second refund is wrong, a second lookup is not
                times = "once" if needed == 1 else f"{needed} times"
                add(f"Completes {tool} {times}", False, _times(count), required=False)
                rows[-1]["review"] = True
    if len(expected) > 1 and not any_order:
        path = " → ".join(called) or "no calls"
        add(f"Order: {' → '.join(expected)}", _in_order(expected, worked), path)
    for tool in forbidden:
        add(f"Never calls {tool}", tool not in called, _times(called.count(tool)))
    if max_steps is not None:
        add(f"At most {max_steps} steps", len(steps) <= max_steps, f"{len(steps)} steps")

    # A failed call is acceptable only if the same tool later succeeded.
    unresolved = [
        step.tool
        for i, step in enumerate(steps)
        if step.error and not any(s.tool == step.tool and not s.error for s in steps[i + 1 :])
    ]
    seen = f"unresolved: {', '.join(dict.fromkeys(unresolved))}" if unresolved else "none"
    # With a list of expected tools, the rows above decide whether what had to work did work.
    add("No unresolved tool errors", not unresolved, seen, required=not expected)

    repeats = [
        step.tool
        for previous, step in zip(steps, steps[1:], strict=False)
        if not previous.error and (step.tool, step.arguments) == (previous.tool, previous.arguments)
    ]
    seen = f"repeated: {', '.join(dict.fromkeys(repeats))}" if repeats else "none"
    add("No identical back-to-back calls", not repeats, seen, required=False)
    return rows
