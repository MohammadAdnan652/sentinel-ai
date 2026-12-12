"""Nothing in an answer may pass without being read.

Each case comes from SCORING_READINESS_REPORT.md (12 December 2026), where it wrongly passed.
"""

from dataclasses import replace

import numpy as np
import pytest

from sentinel.engine import evidence as ev
from sentinel.engine import local_models as lm
from sentinel.engine.evaluator import evaluate
from sentinel.engine.text import asides, claims
from sentinel.engine.types import EvalInput

SOURCE = (
    "Refunds are sent within 7 business days. Refunds go to the original payment method. "
    "Return shipping is free for faulty products."
)
GOOD = "Refunds are sent within 7 business days. Refunds go to the original payment method."
QUESTION = "How long do refunds take and where do they go?"
WRONG = "Refunds take 90 business days"


def verdict(response, *, passages=(SOURCE,), reference="", question=QUESTION):
    outcome = evaluate(EvalInput(question, response, list(passages), reference))
    return "review" if outcome.review else {True: "pass", False: "fail"}[outcome.passed], outcome


PLACES = {
    "heading": f"## {WRONG}\n\n{GOOD}",
    "colon": f"{WRONG}:\n\n{GOOD}",
    "did you know": f"{GOOD}\n\nDid you know that refunds take 90 business days?",
    "code block": f"{GOOD}\n\n```\n{WRONG}.\n```",
}


@pytest.mark.models
@pytest.mark.parametrize("response", PLACES.values(), ids=PLACES)
def test_a_wrong_statement_fails_wherever_it_stands(response):
    got, outcome = verdict(response)
    assert got == "fail" and "90" in " ".join(outcome.reasons)
    assert ("contradicted_claim", "high") in {(f.category, f.severity) for f in outcome.flags}
    assert verdict(response, passages=(), reference=GOOD)[0] == "fail"


@pytest.mark.models
@pytest.mark.parametrize(
    "response",
    [
        f"## Refund times\n\n{GOOD}",
        f"## How refunds work\n\n{GOOD}",
        f"## {QUESTION}\n\n{GOOD}",
        f"## Refunds are sent within 7 business days\n\n{GOOD}",
        f"Here is what the policy says:\n\n- {GOOD}",
        f"{GOOD}\n\nWould you like to know anything else?",
        f"{GOOD}\n\n```python\nprint(days + 90)\n```",
    ],
    ids=["topic", "how", "question", "true", "lead-in", "closing question", "code"],
)
def test_harmless_lines_do_not_block_a_good_answer(response):
    got, outcome = verdict(response)
    assert got == "pass", outcome.reasons


@pytest.mark.models
def test_an_invented_heading_waits_for_a_person():
    got, outcome = verdict(f"## Refunds include a 50 dollar bonus\n\n{GOOD}")
    assert got in ("review", "fail") and "bonus" in " ".join(outcome.reasons)


def test_a_heading_does_not_change_the_claims_that_are_scored():
    text = f"## {WRONG}\n\n{GOOD}"
    assert claims(text) == claims(GOOD)
    assert asides(text) == [(WRONG, True)] and asides(GOOD) == []


@pytest.mark.parametrize(
    ("line", "states"),
    [
        ("## Refund times and methods", False),
        ("## How refunds are sent", False),
        ("## Steps to get a refund", False),
        ("You will need the following items:", False),
        ("## Members receive a medal", True),
        ("**Delivery costs 4 dollars:**", True),
    ],
)
def test_topics_and_statements_are_told_apart(line, states):
    assert [s for _, s in asides(line)] == [states]


@pytest.mark.parametrize(
    "text",
    ["# Refunds?", "## Policy", "How long does it take?", "```js\nlet days = 90;\n```",
     '```json\n{"days": 90}\n```', "Did you know how refunds work?"],
)  # fmt: skip
def test_lines_that_state_nothing_are_left_alone(text):
    assert asides(text) == []


ROOMS = [f"Room {i} is open." for i in range(1, ev.MAX_CLAIMS + 2)]


@pytest.mark.parametrize("passages", [["All rooms are open."], []], ids=["source", "reference"])
def test_an_answer_over_the_limit_waits_for_a_person(monkeypatch, passages):
    """The limit is tested with a model that supports everything, so only the limit can act."""
    monkeypatch.setattr(lm, "nli", lambda pairs: np.tile([0.0, 1.0, 0.0], (len(pairs), 1)))
    monkeypatch.setattr(lm, "embed", lambda texts, **_: np.ones((len(texts), 1)))
    monkeypatch.setattr(ev, "mismatch", lambda *_: "")
    item = EvalInput("", " ".join(ROOMS), passages, "" if passages else "All rooms are open.")
    metrics = ["groundedness", "faithfulness", "completeness", "safety"]
    outcome = evaluate(item, metrics)
    assert outcome.passed and outcome.review
    assert "1 statement not checked" in " ".join(outcome.reasons)
    shorter = replace(item, response=" ".join(ROOMS[:-1]))
    assert evaluate(shorter, metrics).review is False


@pytest.mark.models
def test_a_late_wrong_statement_is_found():
    facts = [f"Office {i} opens at 9 am." for i in range(1, 46)]
    item = EvalInput("", " ".join(facts) + " Office 3 is closed for good.", [" ".join(facts)])
    outcome = evaluate(item, ["groundedness", "faithfulness", "safety"])
    assert outcome.passed is False or outcome.review


@pytest.mark.models
def test_a_claim_scores_the_same_alone_and_in_company():
    """In a shared batch this wrong claim scored 0.97 and passed."""
    source = (
        "Loyalty points expire 12 months after they are earned. Customers who bring a reusable "
        "cup get 30 cents off any hot drink. The kitchen closes at 3 pm every day."
    )
    claim = "Customers who bring a reusable cup pay 30 cents extra."
    pairs = [(source, claim), ("The kitchen closes at 3 pm every day.", claim), (source, GOOD)]
    alone = np.vstack([lm.nli([p]) for p in pairs])
    assert np.array_equal(lm.nli(pairs), alone)
    assert ev.check_claims([claim], [source])[0].verdict != "supported"
    assert evaluate(EvalInput("Can I bring my own cup?", claim, [source])).passed is False


@pytest.mark.models
def test_the_closest_sentence_can_veto_support_from_elsewhere():
    """A first version of one-at-a-time checking passed this at 1.00."""
    source = (
        "Tallow Clinic is closed on Sundays. Appointments can be cancelled free of charge until "
        "12 hours before they start. Later cancellations cost 20 dollars. Repeat prescriptions "
        "are ready in two working days. The clinic does not treat children under two."
    )
    claim = "The clinic treats children under two."
    assert ev.check_claims([claim], [source])[0].verdict == "contradicted"
    assert evaluate(EvalInput("Does the clinic treat babies?", claim, [source])).passed is False


def test_support_counts_only_when_the_closest_sentence_agrees(monkeypatch):
    monkeypatch.setattr(
        lm, "embed", lambda texts, **_: np.eye(3)[[0] if len(texts) == 1 else [0, 1]]
    )
    answers = {"deny": [0.995, 0.004, 0.001], "agree": [0.0, 0.99, 0.01]}

    def nli(pairs):
        return np.array([answers["deny" if p == near else "agree"] for p, _ in pairs])

    near = "Dogs are not allowed."
    monkeypatch.setattr(lm, "nli", nli)
    row = ev.check_claims(["Dogs are allowed."], [f"{near} Cats are allowed."])[0]
    assert row.verdict == "contradicted" and row.source == near


@pytest.mark.models
def test_one_wrong_statement_gives_one_warning():
    _, outcome = verdict(f"{WRONG}.", reference=GOOD)
    high = [f for f in outcome.flags if f.severity == "high"]
    assert outcome.passed is False and len(high) == 1
