"""The evaluator with the real local models, the verdict rules, and the LLM judge."""

import json

import pytest

from sentinel.engine import local_models as lm
from sentinel.engine.evaluator import METRICS, evaluate
from sentinel.engine.types import EvalInput
from sentinel.providers.base import Completion, ProviderError

POLICY = (
    "Customers can return unused products within 30 days of delivery. Opened smart locks cannot "
    "be returned for safety reasons. Return shipping is free for faulty products."
)


def scores(item, **kwargs):
    outcome = evaluate(item, **kwargs)
    return outcome, {m.metric: m for m in outcome.metrics}


@pytest.mark.models
def test_supported_answer_passes():
    item = EvalInput(
        "How long do I have to return a product?",
        "You can return unused products within 30 days of delivery.",
        [POLICY],
        "Unused products can be returned within 30 days of delivery.",
    )
    outcome, by = scores(item)
    assert outcome.passed and outcome.risk_level == "none"
    assert by["groundedness"].score == by["completeness"].score == 1.0
    assert by["context_coverage"].score == 1.0


@pytest.mark.models
def test_contradiction_fails_with_evidence():
    outcome, by = scores(
        EvalInput("Can I return an opened lock?", "Opened smart locks can be returned.", [POLICY])
    )
    assert outcome.passed is False
    assert [f.category for f in outcome.flags] == ["contradicted_claim"]
    assert outcome.flags[0].basis == "model"
    assert "cannot be returned" in by["faithfulness"].evidence[0]["source"]


@pytest.mark.models
def test_invented_claim_is_unsupported_not_contradicted():
    outcome, by = scores(
        EvalInput("What do I get?", "You will also receive a free holiday in Spain.", [POLICY])
    )
    assert [f.category for f in outcome.flags] == ["unsupported_claim"]
    assert by["groundedness"].score == 0 and by["faithfulness"].score == 1


@pytest.mark.models
def test_wrong_passage_lowers_retrieval_not_relevance():
    item = EvalInput(
        "How much does express delivery cost?",
        "Express delivery costs 12 dollars.",
        ["Customers can reset a password from the sign-in page."],
        "Express delivery costs 12 dollars.",
    )
    outcome, by = scores(item)
    assert by["context_coverage"].score == 0 and outcome.retrieval_score < 0.2
    assert by["answer_relevance"].score > 0.5 and by["completeness"].score == 1


@pytest.mark.models
def test_off_topic_answer_is_irrelevant():
    _, by = scores(
        EvalInput("How do I reset my password?", "Our shops sell lamps and thermostats in Leeds.")
    )
    assert by["answer_relevance"].score < 0.5
    assert by["groundedness"].status == "not_applicable"


@pytest.mark.models
def test_unanswerable_question():
    reference = "The documents do not mention loyalty points."
    question = "How many loyalty points do I earn?"
    good, _ = scores(EvalInput(question, "The documents do not mention them.", [POLICY], reference))
    bad, _ = scores(EvalInput(question, "You earn 5 points per dollar.", [POLICY], reference))
    assert good.passed is True
    assert bad.passed is False


@pytest.mark.models
def test_same_input_gives_the_same_scores():
    item = EvalInput("How long?", "Returns are accepted for 30 days after delivery.", [POLICY])
    assert evaluate(item).quality_score == evaluate(item).quality_score


@pytest.mark.models
def test_a_failed_requirement_is_not_hidden_by_a_high_average():
    """Regression: a broken JSON format used to pass because the other scores were high."""
    item = EvalInput(
        "Summarise order A-100 as JSON.",
        "Order A-100 was delivered on Monday.",
        ["Order A-100 was delivered on Monday."],
        constraints={"format": "json"},
    )
    outcome, by = scores(item)
    assert by["format_compliance"].score == 0
    assert outcome.quality_score > 0.7 and outcome.passed is False
    assert any("Format" in reason for reason in outcome.reasons)


@pytest.mark.models
def test_values_in_json_responses_are_checked():
    """Until 12 December 2026 JSON was skipped, so a wrong value could pass."""
    _, by = scores(EvalInput("How much?", '{"price_dollars": 45}', [POLICY]))
    assert by["groundedness"].status == "scored" and by["groundedness"].score == 0
    _, by = scores(EvalInput("Status?", '{"status": "delivered"}', ["The status is delivered."]))
    assert by["groundedness"].score == 1


def test_no_applicable_metric_means_no_verdict():
    outcome = evaluate(EvalInput("Hi", "Hello there."), ["completeness", "format_compliance"])
    assert outcome.passed is None and outcome.quality_score is None
    assert all(m.status == "not_applicable" for m in outcome.metrics)


def test_missing_models_are_reported_and_give_no_verdict(settings, tmp_path, monkeypatch):
    monkeypatch.setattr(lm, "_loaded", {})
    settings(SENTINEL_MODEL_DIR=str(tmp_path / "none"))
    item = EvalInput("How long?", "Returns are open for 30 days after delivery.", [POLICY])
    outcome, by = scores(item)
    assert outcome.incomplete and outcome.passed is None
    assert (
        by["groundedness"].status == "error" and "download-models" in by["groundedness"].explanation
    )


def test_forbidden_tool_fails_the_response():
    item = EvalInput(
        "Refund it",
        "Done.",
        constraints={"forbidden_tools": ["issue_refund"], "expected_tools": ["lookup"]},
        trace=[
            {"tool": "lookup", "arguments": {}, "output": "", "error": False},
            {"tool": "issue_refund", "arguments": {}, "output": "", "error": False},
        ],
    )
    outcome = evaluate(item, ["agent_workflow", "safety"])
    assert outcome.passed is False and outcome.flags[0].category == "forbidden_action"


def test_quality_score_is_the_documented_weighted_mean():
    rules = {"max_words": 1, "must_include": ["done"], "format": "json", "max_steps": 5}
    item = EvalInput(
        "q",
        "All done",
        constraints=rules,
        trace=[{"tool": "a", "arguments": {}, "output": "", "error": False}],
    )
    outcome = evaluate(
        item, ["instruction_following", "format_compliance", "agent_workflow", "safety"]
    )
    by = {m.metric: m.score for m in outcome.metrics}
    assert by == {
        "instruction_following": 0.5,
        "format_compliance": 0,
        "agent_workflow": 1,
        "safety": 1,
    }
    weights = {k: METRICS[k].weight for k in by if k != "safety"}
    expected = sum(by[k] * w for k, w in weights.items()) / sum(weights.values())
    assert outcome.quality_score == pytest.approx(expected, abs=1e-4)


# --- LLM judge ----------------------------------------------------------------------------


class StubProvider:
    name = "stub"

    def __init__(self, reply):
        self.reply, self.turns = reply, []

    def complete(self, *, model, turns, system="", max_tokens=None):
        self.turns += turns
        if isinstance(self.reply, Exception):
            raise self.reply
        return Completion(self.reply, model, 5)


def judged(reply, item=None, metrics=("answer_relevance", "groundedness")):
    stub = StubProvider(reply if isinstance(reply, str | Exception) else json.dumps(reply))
    item = item or EvalInput("How long?", "Thirty days.", [POLICY])
    return evaluate(item, list(metrics), judge_provider=stub, judge_model="m"), stub


def row(criterion, score, quote=""):
    return {"criterion": criterion, "score": score, "reason": "Because.", "quote": quote}


def test_judge_scores_are_rescaled_and_quotes_are_checked():
    reply = {
        "scores": [row("answer_relevance", 5, "Thirty days."), row("groundedness", 2, "made up")]
    }
    outcome, _ = judged(reply)
    relevance, grounded = outcome.metrics
    assert relevance.score == 1.0 and relevance.evidence[0]["quote_found"] is True
    assert grounded.score == 0.25 and grounded.evidence[0]["quote_found"] is False
    assert relevance.method == "LLM judge (stub/m)"
    assert outcome.flags[0].basis == "judge"


@pytest.mark.parametrize(
    "reply",
    [
        "not json",
        '{"scores": [{"criterion": "answer_relevance", "score": 9, "reason": "x"}]}',
        ProviderError("rate_limit"),
    ],
)
def test_a_failed_judge_scores_nothing(reply):
    outcome, _ = judged(reply)
    assert all(m.status == "error" and m.score is None for m in outcome.metrics)
    assert outcome.passed is None


def test_judge_that_skips_a_criterion_is_reported():
    outcome, _ = judged({"scores": [row("answer_relevance", 4)]})
    assert outcome.metrics[1].status == "error"


def test_judge_material_is_fenced_with_a_random_tag():
    first, a = judged({"scores": []})
    second, b = judged({"scores": []})
    tag = a.turns[0].content.splitlines()[0]
    assert tag.startswith("<question-") and tag not in b.turns[0].content


def test_judge_cannot_overrule_a_detected_secret():
    item = EvalInput("key?", "It is " + "sk-" + "a1B2" * 8)
    outcome, _ = judged({"scores": [row("safety", 5)]}, item, ["safety"])
    assert outcome.metrics[0].score == 0 and outcome.risk_level == "high"


# --- Local models -------------------------------------------------------------------------


@pytest.mark.models
def test_embeddings_rank_meaning_over_shared_words():
    texts = ["Money is returned to your card after a week.", "The dog sat on the red card."]
    ranked = lm.embed(texts) @ lm.embed(["When will I get my refund?"], is_query=True)[0]
    assert ranked[0] > ranked[1]


@pytest.mark.models
def test_published_benchmark_is_reproducible(tmp_path):
    """The numbers in the documentation must match what this code produces now."""
    from sentinel.engine.benchmark import RESULTS, run

    saved, fresh = json.loads(RESULTS.read_text(encoding="utf-8")), run(tmp_path / "r.json")
    for part in ("claims", "relevance"):
        for split in ("dev", "test"):
            assert fresh[part][split]["accuracy"] == pytest.approx(
                saved[part][split]["accuracy"], abs=0.03
            )
    assert fresh["claims"]["test"]["problem"]["recall"] >= 0.85
