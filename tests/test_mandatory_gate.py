"""A requirement that was not met fails the answer, whatever the quality score is.

The first group holds every case from the status report of 12 December 2026 that wrongly passed.
"""

import json

import pytest
from sqlalchemy import select

from sentinel.db.models import Result, Run
from sentinel.db.session import session_scope
from sentinel.engine.agent import check_trace, parse_trace
from sentinel.engine.constraints import Constraints
from sentinel.engine.evaluator import evaluate
from sentinel.engine.structured import differences, same, statements
from sentinel.engine.text import is_courtesy
from sentinel.engine.types import EvalInput
from sentinel.errors import Invalid
from sentinel.services import reviews, runs, stats
from sentinel.web.pages import _LAB_DEFAULTS, _constraints_to_form, _form_to_constraints

SOURCE = (
    "Order A-200 arrived broken. Faulty orders are refunded in full. Order A-200 cost 89 dollars."
)
ANSWER = "Order A-200 arrived broken. Faulty orders are refunded in full."
QUESTION = "Please refund order A-200, which arrived broken."
TOOLS = ["lookup_order", "check_policy", "issue_refund"]
DETAILS = {"issue_refund": {"order_id": "A-200", "amount": 89}}


def step(tool, error=False, **arguments):
    return {"tool": tool, "arguments": arguments, "output": "", "error": error}


LOOKUP, POLICY = step("lookup_order", order_id="A-200"), step("check_policy")
REFUND = step("issue_refund", order_id="A-200", amount=89)


def agent(trace, **rules):
    rules = {"expected_tools": TOOLS, "max_steps": 8, **rules}
    return evaluate(EvalInput(QUESTION, ANSWER, [SOURCE], constraints=rules, trace=trace))


def rows(*trace, **rules):
    c = Constraints(**rules)
    return check_trace(
        parse_trace(list(trace)),
        expected=c.expected_tools,
        forbidden=c.forbidden_tools,
        max_steps=c.max_steps,
        details=c.expected_arguments,
        any_order=c.any_tool_order,
    )


def unmet(*trace, **rules):
    return [r["rule"] for r in rows(*trace, **rules) if r["required"] and not r["ok"]]


# --- The seven reported failures ----------------------------------------------------------


@pytest.mark.models
@pytest.mark.parametrize(
    ("trace", "rules", "reason"),
    [
        ([LOOKUP, POLICY, {**REFUND, "error": True}], {}, "Calls issue_refund"),
        ([LOOKUP, POLICY], {}, "Calls issue_refund: not called"),
        ([REFUND, LOOKUP, POLICY], {}, "Order: lookup_order"),
        (
            [LOOKUP, POLICY, step("issue_refund", order_id="A-201", amount=89)],
            {"expected_arguments": DETAILS},
            "order_id was A-201",
        ),
        (
            [LOOKUP, POLICY, step("issue_refund", order_id="A-200", amount=98)],
            {"expected_arguments": DETAILS},
            "amount was 98",
        ),
    ],
    ids=["tool failed", "tool not called", "wrong order", "wrong order number", "wrong amount"],
)
def test_a_failed_agent_requirement_is_not_averaged_away(trace, rules, reason):
    outcome = agent(trace, **rules)
    assert outcome.quality_score >= 0.7  # the average alone would pass
    assert outcome.passed is False and not outcome.review
    assert reason in outcome.reasons[0]


@pytest.mark.models
def test_one_wrong_fact_out_of_two_fails_without_a_source():
    outcome = evaluate(
        EvalInput(
            "How long is the warranty and how long do I have to return it?",
            "The warranty lasts two years. You can return it within 90 days.",
            reference="The warranty lasts two years. You can return it within 30 days.",
        )
    )
    assert outcome.quality_score >= 0.7 and outcome.passed is False
    assert "90 days" in outcome.reasons[0] and "30 days" in outcome.reasons[0]
    assert ("contradicted_claim", "high") in {(f.category, f.severity) for f in outcome.flags}


@pytest.mark.models
def test_an_answer_that_is_half_invented_fails():
    source = "Standard delivery takes 3 to 5 business days."
    outcome = evaluate(
        EvalInput(
            "How long does delivery take?",
            "Standard delivery takes 3 to 5 business days. A free gift comes with every order.",
            [source],
        )
    )
    assert outcome.quality_score >= 0.7 and outcome.passed is False
    assert outcome.reasons[0] == "Not supported by the source: 1 of 2 statements."


TABLE = "| Item | Return window |\n| --- | --- |\n| Thermostat | {} days |"


@pytest.mark.models
@pytest.mark.parametrize(("days", "fine"), [(30, True), (90, False)])
def test_a_table_beside_a_correct_sentence_is_checked(days, fine):
    source = "The return window for a thermostat is 30 days. Returns are free."
    item = EvalInput(
        "What is the return window for a thermostat?",
        "The return window for a thermostat is 30 days.\n\n" + TABLE.format(days),
        [source],
    )
    outcome = evaluate(item)
    assert (outcome.passed is True and not outcome.review) is fine


# --- Good agent runs still pass -----------------------------------------------------------


@pytest.mark.models
@pytest.mark.parametrize(
    ("trace", "rules"),
    [
        ([LOOKUP, POLICY, REFUND], {}),
        ([LOOKUP, POLICY, REFUND], {"expected_arguments": DETAILS}),
        ([{**LOOKUP, "error": True}, LOOKUP, POLICY, REFUND], {"expected_arguments": DETAILS}),
        ([LOOKUP, POLICY, {**REFUND, "error": True}, REFUND], {"expected_arguments": DETAILS}),
        ([LOOKUP, step("read_notes"), POLICY, REFUND], {}),
        ([POLICY, LOOKUP, REFUND], {"any_tool_order": True}),
    ],
    ids=["plain", "details", "lookup retried", "refund retried", "extra read", "any order"],
)
def test_a_good_agent_run_passes(trace, rules):
    outcome = agent(trace, **rules)
    assert outcome.passed is True and not outcome.review, outcome.reasons


# --- The trace rules ----------------------------------------------------------------------


def test_only_a_call_that_worked_counts():
    failed = {**REFUND, "error": True}
    assert unmet(failed, expected_tools=["issue_refund"]) == ["Calls issue_refund"]
    assert not unmet(failed, REFUND, expected_tools=["issue_refund"])
    # With no list of expected tools, an error that was never put right is the requirement.
    assert unmet(failed) == ["No unresolved tool errors"]


def test_a_wrong_call_is_not_excused_by_a_right_one():
    wrong = step("issue_refund", order_id="A-999", amount=89)
    assert unmet(wrong, REFUND, expected_arguments=DETAILS)
    assert not unmet({**wrong, "error": True}, REFUND, expected_arguments=DETAILS)  # no effect


def test_a_tool_with_details_is_expected_even_if_it_is_not_listed():
    assert unmet(LOOKUP, expected_arguments=DETAILS) == ["Calls issue_refund"]


def test_a_repeated_action_asks_for_a_person():
    found = rows(REFUND, REFUND, expected_arguments=DETAILS)
    assert [r["rule"] for r in found if r.get("review")] == ["Completes issue_refund once"]
    assert not unmet(REFUND, REFUND, expected_arguments=DETAILS)


def test_details_without_a_trace_are_an_error_not_a_pass():
    item = EvalInput("Refund it", "Done.", constraints={"expected_arguments": DETAILS})
    outcome = evaluate(item, ["agent_workflow", "safety"])
    assert outcome.passed is not True


@pytest.mark.parametrize(
    ("a", "b", "equal"),
    [
        (89, "89", True),
        ("89.00", 89, True),
        (" a-200 ", "A-200", True),
        ("A-200", "A-201", False),
        (89, 98, False),
        (True, 1, False),
        (None, "", False),
        ([1, "2"], ["1", 2], True),
        ({"id": 1}, {"id": 1, "x": 2}, False),
        ("not a number", 5, False),
    ],
)
def test_details_are_compared_by_value(a, b, equal):
    assert same(a, b) is equal


@pytest.mark.parametrize(
    "rules",
    [
        {"expected_arguments": DETAILS, "forbidden_tools": ["issue_refund"]},
        {"expected_arguments": {"issue_refund": {}}},
        {"expected_arguments": {"": {"a": 1}}},
        {"expected_arguments": {"t": {"a": "x" * 5000}}},
    ],
)
def test_impossible_details_are_refused(rules):
    with pytest.raises(Invalid):
        runs.parse_constraints(rules)


# --- Tables and JSON ----------------------------------------------------------------------


def test_every_value_becomes_a_statement():
    assert statements("| Plan | Price |\n|---|---|\n| Basic | 5 |\n| Pro | - |") == [
        "The price for Basic is 5."
    ]
    nested = {"plans": [{"name": "pro", "storageGb": 200}], "open": True, "note": None}
    assert statements(json.dumps(nested)) == ["Pro storage gb is 200.", "Open is true."]
    assert statements('```json\n{"total": 4}\n```') == ["Total is 4."]
    assert statements("Plain text with a | in it.") == []
    assert statements("{broken json") == []


def test_json_is_compared_with_the_reference_value_by_value():
    wrong, extra = differences('{"id": "A-1", "total": 5, "x": 1}', '{"id": "a-1", "total": 6}')
    assert wrong == [("total: 5", "total: 6")] and extra == ["x: 1"]
    assert differences('{"total": "6.0"}', '{"total": 6}') == ([], [])
    old, new = TABLE.format(30), TABLE.format(90)
    assert len(differences(new, old)[0]) == 1 and differences(old, old) == ([], [])


@pytest.mark.models
def test_wrong_json_fails_against_a_source_and_a_reference():
    source = "Order C-9 contains 4 chairs and was shipped on Tuesday."
    good, bad = '{"order_id": "C-9", "chairs": 4}', '{"order_id": "C-9", "chairs": 7}'
    question = "How many chairs are in order C-9? Reply as JSON."
    assert evaluate(EvalInput(question, good, [source])).passed is True
    assert evaluate(EvalInput(question, bad, [source])).passed is False
    assert evaluate(EvalInput(question, bad, reference=good)).passed is False


def test_polite_phrases_need_no_source():
    assert is_courtesy("Let me know if you need anything else.")
    assert is_courtesy("I'm happy to help.")
    assert not is_courtesy("Your refund has been sent.")


# --- Review, old data and the form --------------------------------------------------------


@pytest.mark.models
def test_a_small_unsupported_part_waits_for_a_person(web, make_user, make_project):
    user = make_user()
    web.sign_in(user)
    data = {
        "project_id": make_project(user),
        "question": "How long does delivery take and what does it cost?",
        "response": "Standard delivery takes 3 to 5 business days. Standard delivery costs 4 "
        "dollars. The head office is in Lisbon.",
        "context": "Standard delivery takes 3 to 5 business days. Standard delivery costs 4 "
        "dollars.",
        "metrics": ["groundedness", "faithfulness", "safety"],
        "threshold": "0.6",
    }
    page = web.post("/evaluate", data)
    assert page.status_code == 200
    with session_scope() as db:
        result = db.scalar(select(Result).join(Run))
        assert result.passed and result.held and stats.verdict(result) == "needs_review"
        assert "Lisbon" in " ".join(result.verdict_reasons)
        result_id = result.id
    assert web.get(f"/results/{result_id}").status_code == 200
    with session_scope() as db:
        reviews.decide(db, user, result_id, "approved", "Checked.")
    with session_scope() as db:
        assert stats.verdict(db.get_one(Result, result_id)) == "passed"


def test_old_rules_load_unchanged():
    old = {"expected_tools": ["a", "b"], "forbidden_tools": ["c"], "max_steps": 4}
    assert runs.parse_constraints(old) == old
    assert _constraints_to_form(old)["expected_tools"] == "a\nb"


def test_new_rules_survive_the_form():
    rules = runs.parse_constraints(
        {"expected_tools": TOOLS, "expected_arguments": DETAILS, "any_tool_order": True}
    )
    form = {**_LAB_DEFAULTS, **_constraints_to_form(rules)}
    assert _form_to_constraints(form) == rules
    with pytest.raises(Invalid, match="not valid JSON"):
        _form_to_constraints({**_LAB_DEFAULTS, "expected_tools": "issue_refund {order: A-200}"})
