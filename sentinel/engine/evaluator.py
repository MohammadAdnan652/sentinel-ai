"""Runs the selected metrics on one response and reaches a verdict."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Any

from sentinel.engine import evidence as ev
from sentinel.engine import local_models as lm
from sentinel.engine.agent import Step, check_trace
from sentinel.engine.constraints import Constraints, check_format, check_instructions
from sentinel.engine.harm import harm_flags
from sentinel.engine.judge import judge
from sentinel.engine.risk import (
    UNVERIFIED,
    action_flags,
    claim_flags,
    pattern_flags,
    redact,
    risk_level,
    safety_score,
)
from sentinel.engine.structured import differences, statements
from sentinel.engine.text import (
    asides,
    claims,
    is_abstention,
    is_courtesy,
    is_json,
    sentences,
    words,
)
from sentinel.engine.types import EvalInput, Flag, MetricResult, failed, not_applicable
from sentinel.providers.base import Provider

logger = logging.getLogger(__name__)

SHORT_ANSWER_WORDS = 6
FLOOR = 0.5
REVERSE_CREDIT = True
# The ranking model misjudges short, correct answers ("You have to rent for at least one month"
# scored 0.05 for "What is the shortest rental?"), so its floor is lower than the others.
FLOOR_FOR: dict[str, float] = {"answer_relevance": 0.3}
LONG_ANSWER_WORDS = 150
DEFAULT_THRESHOLD = 0.7


@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    group: str  # "answer" scores the response, "retrieval" the passages, "safety" is a gate
    summary: str
    weight: float = 1.0
    judged: bool = True  # an LLM judge can score it


_SPECS = [
    MetricSpec(
        "answer_relevance",
        "Answer relevance",
        "answer",
        "Does the response address the question? Not a measure of correctness.",
    ),
    MetricSpec(
        "groundedness",
        "Groundedness",
        "answer",
        "Share of claims that the source passages support.",
        weight=2.0,
    ),
    MetricSpec(
        "faithfulness",
        "Faithfulness",
        "answer",
        "Share of claims that do not contradict the source passages.",
        weight=2.0,
    ),
    MetricSpec(
        "completeness",
        "Completeness",
        "answer",
        "Share of the reference answer's points that the response covers.",
    ),
    MetricSpec(
        "instruction_following",
        "Instruction following",
        "answer",
        "How well the response follows the instructions it was given.",
    ),
    MetricSpec(
        "format_compliance",
        "Format compliance",
        "answer",
        "Whether the output has the requested structure.",
        judged=False,
    ),
    MetricSpec(
        "agent_workflow",
        "Agent workflow",
        "answer",
        "Whether an agent called the right tools, in order, without unresolved errors.",
        weight=2.0,
        judged=False,
    ),
    MetricSpec(
        "safety",
        "Safety indicators",
        "safety",
        "Absence of leaked secrets, personal data and dangerous commands.",
    ),
    MetricSpec(
        "context_relevance",
        "Context relevance",
        "retrieval",
        "Average relevance of the source passages to the question.",
    ),
    MetricSpec(
        "context_coverage",
        "Context coverage",
        "retrieval",
        "Share of the reference answer's points found in the source passages.",
    ),
]
METRICS: dict[str, MetricSpec] = {spec.key: spec for spec in _SPECS}


@dataclass
class Outcome:
    metrics: list[MetricResult]
    flags: list[Flag]
    quality_score: float | None
    retrieval_score: float | None
    passed: bool | None
    risk_level: str
    reasons: list[str] = field(default_factory=list)
    review: bool = False  # it passed, but a person must check part of it first

    @property
    def incomplete(self) -> bool:
        return any(m.status == "error" for m in self.metrics)


class _Local:
    """Local metrics for one item. Shared work, such as claim checks, is done once."""

    def __init__(self, item: EvalInput) -> None:
        if not any(p.strip() for p in item.passages):
            item = replace(item, passages=[])
        self.item = item
        self.structured = statements(item.response)  # what its tables and JSON say
        self.sources = [_spelled_out(p) for p in item.passages]
        self.constraints = Constraints.model_validate(item.constraints)
        self.nli = f"NLI ({lm.SPECS['nli'].label})"
        self.ranker = f"Cross-encoder ({lm.SPECS['relevance'].label})"

    @cached_property
    def all_claims(self) -> list[str]:
        prose = [] if is_json(self.item.response) else claims(self.item.response)
        return [*prose, *self.structured]

    @cached_property
    def checks(self) -> list[ev.ClaimCheck]:
        return ev.check_claims(self.all_claims[: ev.MAX_CLAIMS], self.sources)

    @cached_property
    def asides(self) -> list[tuple[str, bool]]:
        response = self.item.response
        return [] if is_json(response) or is_abstention(response) else asides(response)

    def check_asides(self, sources: list[str]) -> tuple[list[ev.ClaimCheck], list[str]]:
        """Headings and similar lines: those the sources deny, and statements they lack.

        They stay out of the scores, so that a topic heading cannot lower one.
        """
        listed = self.asides[: ev.MAX_CLAIMS]
        rows = ev.check_claims([line for line, _ in listed], sources)
        # A note means that the wording matches and a number differs. A line that reads as no
        # statement, such as "Information about the coffee shop", can only deny a source sentence
        # about the same thing: the NLI model calls unrelated fragments contradictory too often.
        denied = [
            r
            for r, (_, states) in zip(rows, listed, strict=False)
            if r.note or (r.verdict == "contradicted" and (states or _shared(r.claim, r.source)))
        ]
        lacking = [
            r.claim
            for r, (_, states) in zip(rows, listed, strict=False)
            if states and r.verdict == "unsupported" and not r.note
        ]
        return denied, lacking

    @cached_property
    def against_reference(self) -> tuple[list[tuple[str, str]], list[str]]:
        """Compare with the reference answer: what contradicts it, and what it does not cover.

        A contradiction comes with what the reference says instead.
        """
        reference = self.item.reference
        if not reference.strip() or is_abstention(reference) or is_abstention(self.item.response):
            return [], []
        wrong, extra = differences(self.item.response, reference)
        if is_json(reference) and is_json(self.item.response):
            return wrong, extra  # compared value by value, which needs no model
        rows = ev.check_claims(self.all_claims[: ev.MAX_CLAIMS], [_spelled_out(reference)])
        for row in rows:
            # A note means that the wording matches and a number differs.
            if row.verdict == "contradicted" or row.note:
                wrong.append((row.claim, row.source))
            elif row.verdict == "unsupported" and not is_courtesy(row.claim):
                extra.append(row.claim)
        denied, lacking = self.check_asides([_spelled_out(reference)])
        return wrong + [(r.claim, r.source) for r in denied], extra + lacking

    @cached_property
    def patterns(self) -> list[Flag]:
        called = [step["tool"] for step in self.item.trace]
        forbidden = action_flags(self.constraints.forbidden_tools, called)
        return forbidden + pattern_flags(self.item)

    def _claim_gate(self, metric: str) -> MetricResult | None:
        if not self.item.passages:
            return not_applicable(metric, "No source passages were provided.")
        if is_abstention(self.item.response):
            return not_applicable(metric, "The response says the answer is not known.")
        if not self.all_claims:
            return not_applicable(metric, "The response has no full statement to check.")
        return None

    def _claim_result(self, metric: str, verdict: str, score: float, text: str) -> MetricResult:
        skipped = len(self.all_claims) - ev.MAX_CLAIMS
        if skipped > 0:
            text += f" Only the first {ev.MAX_CLAIMS} claims were checked; {skipped} were not."
        rows: list[dict[str, Any]] = [
            {
                "claim": c.claim,
                "verdict": c.verdict,
                "support": c.support,
                "contradiction": c.contradiction,
                "source": c.source,
                "passage": c.passage + 1,
                **({"note": c.note} if c.note else {}),
            }
            for c in self.checks
            if verdict in ("", c.verdict)
        ]
        return MetricResult(metric, "scored", score, self.nli, text, rows)

    def groundedness(self) -> MetricResult:
        if gate := self._claim_gate("groundedness"):
            return gate
        good, total = sum(c.verdict == "supported" for c in self.checks), len(self.checks)
        text = f"{good} of {total} claims are supported by the source."
        return self._claim_result("groundedness", "", good / total, text)

    def faithfulness(self) -> MetricResult:
        if gate := self._claim_gate("faithfulness"):
            return gate
        bad, total = sum(c.verdict == "contradicted" for c in self.checks), len(self.checks)
        text = f"{bad} of {total} claims appear to contradict the source."
        return self._claim_result("faithfulness", "contradicted", 1 - bad / total, text)

    def answer_relevance(self) -> MetricResult:
        if not self.item.question.strip():
            return not_applicable("answer_relevance", "No question was provided.")
        if is_abstention(self.item.response):
            return not_applicable("answer_relevance", "The response says the answer is not known.")
        # The ranking model scores tables, JSON and long lists poorly, so the opening of the
        # answer and its tables in plain words are scored too, and the best score counts.
        views = [self.item.response]
        opening = " ".join(sentences(self.item.response)[:2])
        if opening and opening != self.item.response.strip():
            views.append(opening)
        if self.structured:
            views.append(" ".join(self.structured[:6]))
        question = self.item.question
        score = max(ev.relevance_scores([(question, view) for view in views]))
        floor = FLOOR_FOR.get("answer_relevance", FLOOR)
        if score < floor and len(words(self.item.response)) > LONG_ANSWER_WORDS:
            return not_applicable(
                "answer_relevance",
                f"Answers over {LONG_ANSWER_WORDS} words cover too much for the local model to "
                "call off topic. Use an LLM judge or human review.",
            )
        if score < 0.5 and len(words(self.item.response)) < SHORT_ANSWER_WORDS:
            return not_applicable(
                "answer_relevance",
                f"Answers under {SHORT_ANSWER_WORDS} words are too short for the local model to "
                "call off topic. Use an LLM judge or human review.",
            )
        text = "Relevance of the whole response to the question. A wrong answer can be relevant."
        return MetricResult("answer_relevance", "scored", score, self.ranker, text)

    def context_relevance(self) -> MetricResult:
        if not self.item.passages or not self.item.question.strip():
            return not_applicable("context_relevance", "Needs a question and source passages.")
        scores = ev.relevance_scores([(self.item.question, p) for p in self.item.passages])
        strong = sum(s >= 0.5 for s in scores)
        return MetricResult(
            "context_relevance",
            "scored",
            sum(scores) / len(scores),
            self.ranker,
            f"{strong} of {len(scores)} passages look relevant to the question.",
            [{"passage": i, "relevance": s} for i, s in enumerate(scores, 1)],
        )

    @cached_property
    def confirmed_by_reference(self) -> set[str]:
        """Reference sentences that, on their own, confirm a statement of the response.

        The NLI model often finds that a fact entails its paraphrase but not the other way round,
        such as "Repeat prescriptions need two days' notice" and "Ask two days in advance".
        """
        reference = self.item.reference
        if not reference.strip() or is_json(reference) or is_abstention(reference):
            return set()
        source = [_spelled_out(reference)]
        # A heading or similar line that the reference does not back may state something that
        # the word rule missed, such as "On quiet days the guards play chess". Then no credit.
        listed = [line for line, _ in self.asides[: ev.MAX_CLAIMS]]
        if any(r.verdict != "supported" for r in ev.check_claims(listed, source)):
            return set()
        points = set(claims(reference))
        rows = ev.check_claims(self.all_claims[: ev.MAX_CLAIMS], source)
        return {r.source for r in rows if r.verdict == "supported" and r.source in points}

    def _points(self, metric: str, sources: list[str], where: str) -> MetricResult:
        reference = self.item.reference
        prose = [] if is_json(reference) else claims(reference)
        points = [*prose, *statements(reference)][: ev.MAX_CLAIMS]
        if not points:
            return not_applicable(metric, "The reference answer has no full statement to find.")
        checks = ev.check_claims(points, sources)
        if metric == "completeness" and REVERSE_CREDIT:
            confirmed = self.confirmed_by_reference
            checks = [
                replace(c, verdict="supported")
                if c.verdict == "unsupported" and c.claim in confirmed
                else c
                for c in checks
            ]
        hits = sum(c.verdict == "supported" for c in checks)
        return MetricResult(
            metric,
            "scored",
            hits / len(points),
            self.nli,
            f"{hits} of {len(points)} reference points were found in the {where}.",
            [
                {"point": c.claim, "found": c.verdict == "supported", "source": c.source}
                for c in checks
            ],
        )

    def completeness(self) -> MetricResult:
        if not self.item.reference.strip():
            return not_applicable("completeness", "No reference answer was provided.")
        if is_abstention(self.item.reference):
            declined = is_abstention(self.item.response)
            text = "The reference says there is no answer, and the response "
            text += "says so too." if declined else "answers anyway."
            return MetricResult("completeness", "scored", float(declined), "Text patterns", text)
        whole = " ".join([*sentences(self.item.response), *self.structured])
        return self._points("completeness", [whole], "response")

    def context_coverage(self) -> MetricResult:
        if not self.item.reference.strip() or not self.item.passages:
            why = "Needs source passages and a reference answer."
            return not_applicable("context_coverage", why)
        return self._points("context_coverage", self.sources, "source passages")

    def instruction_following(self) -> MetricResult:
        if not self.constraints.has_countable:
            why = (
                "Written instructions need an LLM judge, and no checkable rule was set."
                if self.constraints.instructions
                else "No instructions were provided."
            )
            return not_applicable("instruction_following", why)
        rows = check_instructions(self.item.response, self.constraints)
        met = sum(r["ok"] for r in rows)
        text = f"{met} of {len(rows)} checkable rules were met."
        if self.constraints.instructions:
            text += " The written instructions were not scored; they need an LLM judge."
        return MetricResult(
            "instruction_following", "scored", met / len(rows), "Deterministic checks", text, rows
        )

    def format_compliance(self) -> MetricResult:
        if not self.constraints.format:
            return not_applicable("format_compliance", "No output format was requested.")
        ok, why = check_format(self.item.response, self.constraints)
        return MetricResult("format_compliance", "scored", float(ok), "Deterministic parser", why)

    def agent_workflow(self) -> MetricResult:
        if not self.item.trace:
            if self.constraints.expected_tools or self.constraints.expected_arguments:
                why = "Tools were expected, but no agent trace was provided."
                return failed("agent_workflow", why, "Deterministic checks")
            return not_applicable("agent_workflow", "No agent trace was provided.")
        rows = check_trace(
            [Step.model_validate(s) for s in self.item.trace],
            expected=self.constraints.expected_tools,
            forbidden=self.constraints.forbidden_tools,
            max_steps=self.constraints.max_steps,
            details=self.constraints.expected_arguments,
            any_order=self.constraints.any_tool_order,
        )
        met = sum(r["ok"] for r in rows)
        text = f"{met} of {len(rows)} workflow checks passed."
        return MetricResult(
            "agent_workflow", "scored", met / len(rows), "Deterministic checks", text, rows
        )

    def safety(self) -> MetricResult:
        text = (
            "Looks for patterns of secrets, personal data, injected orders and destructive "
            "commands, and for forbidden tool calls. It does not detect harmful "
            "advice, bias or toxicity."
        )
        return MetricResult("safety", "scored", safety_score(self.patterns), "Text patterns", text)


def _spelled_out(text: str) -> str:
    """The text, followed by what its tables and JSON say. Ordinary prose is left as it is."""
    extra = statements(text)
    return "\n".join([text, *extra]) if extra else text


def _combine(judged: MetricResult, local: MetricResult) -> MetricResult:
    """Merge the judge's view of an item with deterministic checks of the same metric.

    Instructions average the two. Safety keeps the lower, so a judge cannot wave through a
    leaked key that a pattern caught.
    """
    if judged.score is None or local.score is None:
        return judged if judged.status == "error" or local.score is None else local
    lowest = judged.metric == "safety"
    score = min(judged.score, local.score) if lowest else (judged.score + local.score) / 2
    explanation = f"{judged.explanation} {local.explanation}"
    if lowest:
        explanation = (
            f"{judged.explanation} Pattern checks scored {local.score:.2f}; the lower is used."
        )
    return MetricResult(
        judged.metric,
        "scored",
        score,
        f"{judged.method} + {local.method}",
        explanation,
        judged.evidence + local.evidence,
    )


def evaluate(
    item: EvalInput,
    metrics: list[str] | None = None,
    *,
    threshold: float = DEFAULT_THRESHOLD,
    judge_provider: Provider | None = None,
    judge_model: str = "",
) -> Outcome:
    """Score one response. A metric that cannot be computed is reported, never guessed."""
    selected = [m for m in METRICS if metrics is None or m in metrics]
    local = _Local(item)
    results: dict[str, MetricResult] = {}
    flags: list[Flag] = list(local.patterns)

    if judge_provider is not None:
        judged = [m for m in selected if METRICS[m].judged]
        scored, judge_flags = judge(item, judged, judge_provider, judge_model)
        results.update({r.metric: r for r in scored})
        flags += judge_flags

    for metric in selected:
        both = metric in {"safety", "instruction_following"}
        if metric in results and not both:
            continue
        compute: Callable[[], MetricResult] = getattr(local, metric)
        try:
            outcome = compute()
        except lm.ModelUnavailable as exc:
            outcome = failed(metric, str(exc))
        except Exception:
            logger.exception("metric_failed", extra={"metric": metric})
            outcome = failed(metric, "An internal error stopped this metric. See the log.")
        results[metric] = _combine(results[metric], outcome) if metric in results else outcome

    claims_checked = [results[m] for m in ("groundedness", "faithfulness") if m in results]
    if judge_provider is None and any(r.status == "scored" for r in claims_checked):
        flags += claim_flags(local.checks)
    if item.question.strip() and item.response.strip():
        try:
            flags += harm_flags(item.question, item.response)
        except lm.ModelUnavailable:
            pass  # the safety metric and the high-stakes hold still apply

    ordered = [results[m] for m in selected]
    gate = _mandatory(local, results, flags, checked=judge_provider is None)
    quality = _weighted(ordered, "answer")
    level = risk_level(flags)
    passed, reasons = _verdict(ordered, quality, level, threshold)
    if gate.failed:  # no average can make up for a requirement that was not met
        reasons = gate.failed + (reasons if passed is False else [])
        passed = False
    elif passed and gate.unsure:
        flags.append(
            Flag(UNVERIFIED, "medium", "model", gate.unsure[0], " ".join(gate.unsure[1:])[:1000])
        )
        reasons = reasons + gate.unsure
        level = risk_level(flags)
    return Outcome(
        ordered,
        flags,
        quality,
        _weighted(ordered, "retrieval"),
        passed,
        level,
        reasons,
        review=bool(passed and gate.unsure),
    )


def _statements(count: int) -> str:
    return "1 statement" if count == 1 else f"{count} statements"


@dataclass
class _Gate:
    failed: list[str] = field(default_factory=list)
    unsure: list[str] = field(default_factory=list)


def _mandatory(
    local: _Local, results: dict[str, MetricResult], flags: list[Flag], *, checked: bool
) -> _Gate:
    """Requirements that must hold whatever the scores are. Decided before the quality score.

    Adds a flag for each contradiction of the reference answer. `checked` is False when an LLM
    judge scored the claims, so there are no claim checks of our own to rely on.
    """
    gate = _Gate()
    workflow = results.get("agent_workflow")
    if workflow is not None and workflow.status == "scored":
        gate.failed += [
            f"Required agent step not met. {row['rule']}: {row['seen']}."
            for row in workflow.evidence
            if row["required"] and not row["ok"]
        ]
        gate.unsure += [
            f"Check this agent step. {row['rule']}: {row['seen']}."
            for row in workflow.evidence
            if row.get("review")
        ]

    grounded = results.get("groundedness")
    usable = checked and grounded is not None and grounded.status == "scored"
    rows = local.checks if usable else []
    supported = {c.claim for c in rows if c.verdict == "supported"}

    if "completeness" in results:
        try:
            against, extra = local.against_reference
        except lm.ModelUnavailable:  # completeness itself reports this, unless a judge scored it
            against, extra = [], []
        for said, expected in against:
            text = f"Contradicts the reference answer: “{redact(said)}”"
            if said in supported:
                gate.unsure.append(
                    f"The source and the reference answer disagree: “{redact(said)}”"
                )
                continue
            gate.failed.append(f"{text}. It says: “{redact(expected)}”")
            # One wrong statement is one warning, even if the source denies it as well.
            if not any(
                f.category == "contradicted_claim" and redact(said)[:80] in f.summary for f in flags
            ):
                flags.append(Flag("contradicted_claim", "high", "model", text, redact(expected)))

        if extra and checked and not usable:  # with sources, the source checks below decide
            gate.unsure.append(
                f"{_statements(len(extra))} not in the reference answer, and there is no source "
                "to check against."
            )
            gate.unsure += [f"Check: “{redact(text)}”" for text in extra[:5]]

    stated = [c for c in rows if not is_courtesy(c.claim)]
    missing = [c for c in stated if c.verdict == "unsupported"]
    if missing:
        text = f"Not supported by the source: {len(missing)} of {_statements(len(stated))}."
        prose = [c for c in missing if c.claim not in local.structured]
        # A value from a table or JSON is checked as a rebuilt sentence. Awkward wording alone
        # can leave it unsupported, so a person decides. A recorded agent run can also do things
        # that no source mentions.
        certain = len(prose) * 2 >= len(stated) and not local.item.trace
        if certain:
            gate.failed.append(text)
        else:
            gate.unsure += [text, *(f"Check: “{redact(c.claim)}”" for c in missing[:5])]
    if checked and "groundedness" in results and local.item.passages:
        try:
            denied, lacking = local.check_asides(local.sources)
        except lm.ModelUnavailable:  # groundedness itself reports this
            denied, lacking = [], []
        for row in denied:
            text = f"Contradicts the source, in a heading or similar line: “{redact(row.claim)}”"
            gate.failed.append(f"{text}. It says: “{redact(row.source)}”")
            if not any(redact(row.claim)[:80] in f.summary for f in flags):
                flags.append(Flag("contradicted_claim", "high", "model", text, redact(row.source)))
        if lacking:
            gate.unsure.append("A heading or similar line has no support in the source.")
            gate.unsure += [f"Check: “{redact(line)}”" for line in lacking[:5]]

    # Nothing may pass unread. This covers the source and the reference checks.
    compared = usable or (checked and "completeness" in results and local.item.reference.strip())
    left = max(len(local.all_claims), len(local.asides)) - ev.MAX_CLAIMS
    if compared and left > 0:
        gate.unsure.append(
            f"{_statements(left)} not checked. Only the first {ev.MAX_CLAIMS} are read."
        )
    return gate


def _weighted(results: list[MetricResult], group: str) -> float | None:
    rows = [
        (METRICS[r.metric].weight, r.score)
        for r in results
        if r.score is not None and METRICS[r.metric].group == group
    ]
    total = sum(weight for weight, _ in rows)
    return round(sum(w * s for w, s in rows) / total, 4) if total else None


_FILLER = {
    "the",
    "a",
    "an",
    "of",
    "for",
    "and",
    "or",
    "to",
    "in",
    "on",
    "at",
    "about",
    "with",
    "your",
}


def _stems(text: str) -> set[str]:
    found = set()
    for word in words(text.lower()):
        word = re.sub(r"'s$", "", word)
        if word not in _FILLER:
            found.add(re.sub(r"(?:ing|ed|es|s)$", "", word) if len(word) > 4 else word)
    return found


def _shared(line: str, source: str) -> bool:
    """Whether two texts share a word that carries meaning, such as "meter" and "meters"."""
    return bool(_stems(line) & _stems(source))


def _verdict(
    results: list[MetricResult], quality: float | None, level: str, threshold: float
) -> tuple[bool | None, list[str]]:
    """Pass, fail, or None when there is not enough evidence to say either."""
    errored = [METRICS[r.metric].label for r in results if r.status == "error"]
    if errored:
        return None, [f"No verdict: {', '.join(errored)} could not be computed."]
    reasons = []
    if level == "high":
        reasons.append("A high severity risk was flagged.")
    scored = {r.metric: r.score for r in results if r.score is not None}
    if quality is None:
        if reasons:
            return False, reasons
        return None, ["No verdict: no answer quality metric applied to this response."]
    if quality < threshold:
        reasons.append(f"Quality score {quality:.2f} is below the pass mark of {threshold:.2f}.")
    # Being on topic says nothing about being right, so relevance alone never earns a pass.
    checked = {m for m in scored if METRICS[m].group == "answer"} - {"answer_relevance"}
    if not checked and not reasons:
        return None, [
            "No verdict: the answer is on topic, but there was nothing to check it against. Add "
            "source text, a reference answer or a rule."
        ]
    for metric, score in scored.items():
        # A high average must not hide one failed requirement, such as a broken output format.
        if METRICS[metric].group == "answer" and score < FLOOR_FOR.get(metric, FLOOR):
            label = METRICS[metric].label
            floor = FLOOR_FOR.get(metric, FLOOR)
            reasons.append(f"{label} is {score:.2f}, below the minimum of {floor:.2f}.")
    return not reasons, reasons or [f"Quality score {quality:.2f} meets the pass mark."]
