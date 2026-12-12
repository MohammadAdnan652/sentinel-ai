"""Creating evaluation runs and executing them in the background."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session as Db
from sqlalchemy.orm import object_session

from sentinel.config import get_settings
from sentinel.db.models import (
    MetricScore,
    Result,
    ResultStatus,
    RiskFlag,
    Role,
    Run,
    RunStatus,
    TestCase,
    User,
    utcnow,
)
from sentinel.db.session import session_scope
from sentinel.engine import local_models as lm
from sentinel.engine.agent import parse_trace
from sentinel.engine.constraints import Constraints
from sentinel.engine.evaluator import DEFAULT_THRESHOLD, METRICS, Outcome, evaluate
from sentinel.engine.text import chunk
from sentinel.engine.types import EvalInput
from sentinel.errors import Invalid, NotFound
from sentinel.providers.base import Completion, ProviderError, Turn
from sentinel.providers.registry import estimate_cost, get_provider, parse_target
from sentinel.security import require
from sentinel.services import audit, projects, safeguard

logger = logging.getLogger(__name__)

MAX_RESULTS = 60
MAX_PROMPT, MAX_RESPONSE, MAX_CONTEXT, MAX_REFERENCE = 20_000, 50_000, 100_000, 20_000
LOCAL = "local"

RAG_SYSTEM = (
    "Answer the question using only the numbered sources. If the sources do not contain the "
    "answer, say that they do not."
)


class RunConfig(BaseModel):
    """Saved with every run, so that a result can always be traced to how it was produced."""

    model_config = ConfigDict(extra="forbid")

    metrics: list[str] = Field(default_factory=lambda: list(METRICS), min_length=1)
    threshold: float = Field(DEFAULT_THRESHOLD, ge=0, le=1)
    evaluator: str = LOCAL  # "local", or "provider/model" for an LLM judge
    system_prompt: str = Field("", max_length=8_000)

    @field_validator("metrics")
    @classmethod
    def _known(cls, value: list[str]) -> list[str]:
        if unknown := set(value) - set(METRICS):
            raise ValueError(f"Unknown metric: {', '.join(sorted(unknown))}")
        return [m for m in METRICS if m in value]

    @field_validator("evaluator")
    @classmethod
    def _usable(cls, value: str) -> str:
        if value != LOCAL:
            parse_target(value)
        return value


@dataclass
class Item:
    """One response to evaluate, or one prompt to send to a model first."""

    prompt: str
    response: str = ""
    passages: list[dict[str, Any]] = field(default_factory=list)
    reference: str = ""
    constraints: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)
    case_name: str = ""
    provider: str = ""
    model: str = ""
    generate: bool = False
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None
    high_stakes: list[str] = field(default_factory=list)  # topics set by hand


def context_to_passages(context: str) -> list[dict[str, Any]]:
    """Split pasted context. Blank lines separate sources; long ones are chunked."""
    blocks = [b for b in context.replace("\r\n", "\n").split("\n\n") if b.strip()]
    return [
        {"text": piece.text, "source": f"Pasted context {number}"}
        for number, block in enumerate(blocks, 1)
        for piece in chunk(block)
    ]


def first_error(exc: ValidationError) -> str:
    return str(exc.errors()[0]["msg"]).removeprefix("Value error, ")


def parse_config(values: dict[str, Any]) -> RunConfig:
    try:
        return RunConfig.model_validate(values)
    except ValidationError as exc:
        raise Invalid(first_error(exc)) from None


def parse_constraints(values: dict[str, Any]) -> dict[str, Any]:
    try:
        return Constraints.model_validate(values).compact()
    except ValidationError as exc:
        raise Invalid(first_error(exc)) from None


def parse_steps(value: Any) -> list[dict[str, Any]]:
    try:
        return [step.model_dump() for step in parse_trace(value)]
    except ValueError as exc:
        raise Invalid(str(exc)) from None


def _check(item: Item) -> None:
    if not item.prompt.strip():
        raise Invalid("Enter the question or prompt.")
    if not item.generate and not item.response.strip():
        raise Invalid("Enter the response to evaluate.")
    limits = [
        ("prompt", len(item.prompt), MAX_PROMPT),
        ("response", len(item.response), MAX_RESPONSE),
        ("context", sum(len(p["text"]) for p in item.passages), MAX_CONTEXT),
        ("reference answer", len(item.reference), MAX_REFERENCE),
    ]
    for label, size, limit in limits:
        if size > limit:
            raise Invalid(f"The {label} is longer than {limit:,} characters.")
    if item.generate:
        try:
            parse_target(f"{item.provider}/{item.model}")
        except ValueError as exc:
            raise Invalid(str(exc)) from None


def create(
    db: Db,
    user: User,
    project_id: str,
    *,
    name: str,
    kind: str,
    items: list[Item],
    config: RunConfig,
    parent_result_id: str | None = None,
) -> Run:
    """Save a queued run. Call `submit` after the transaction has been committed."""
    require(user, Role.EVALUATOR)
    project = projects.get(db, user, project_id)
    name = name.strip()
    if not 1 <= len(name) <= 160:
        raise Invalid("Enter a run name of up to 160 characters.")
    if not items:
        raise Invalid("There is nothing to evaluate.")
    if len(items) > MAX_RESULTS:
        raise Invalid(f"One run can hold up to {MAX_RESULTS} results. This one has {len(items)}.")
    for item in items:
        _check(item)
    snapshot = config.model_dump()
    snapshot["weights"] = {m: METRICS[m].weight for m in config.metrics}
    snapshot["local_models"] = {key: spec.label for key, spec in lm.SPECS.items()}
    run = Run(
        project_id=project.id,
        name=name,
        kind=kind,
        config=snapshot,
        is_sample=project.is_sample,
        created_by=user.id,
        parent_result_id=parent_result_id,
        results=[
            Result(
                ordinal=i,
                case_name=item.case_name[:160],
                prompt=item.prompt.strip(),
                passages=item.passages,
                reference=item.reference.strip(),
                constraints=item.constraints,
                trace=item.trace,
                provider=item.provider,
                model=item.model.strip()[:120],
                response=item.response.strip(),
                generate=item.generate,
                latency_ms=item.latency_ms,
                input_tokens=item.input_tokens,
                output_tokens=item.output_tokens,
                cost_usd=item.cost_usd,
                high_stakes=safeguard.declared(item.high_stakes),
            )
            for i, item in enumerate(items)
        ],
    )
    db.add(run)
    db.flush()
    audit.record(
        db,
        user,
        "run.created",
        entity="run",
        entity_id=run.id,
        project_id=project.id,
        kind=kind,
        results=len(items),
        evaluator=config.evaluator,
    )
    return run


def get(db: Db, user: User, run_id: str) -> Run:
    query = select(Run).where(Run.id == run_id, Run.project_id.in_(projects.visible_ids(user)))
    if run := db.scalar(query):
        return run
    raise NotFound("Run not found.")


def get_result(db: Db, user: User, result_id: str) -> Result:
    query = (
        select(Result)
        .join(Run)
        .where(Result.id == result_id, Run.project_id.in_(projects.visible_ids(user)))
    )
    if result := db.scalar(query):
        return result
    raise NotFound("Result not found.")


def started_by(result: Result, user_id: str) -> bool:
    """Did this person start the run, or an earlier run that it repeats?

    A repeat run belongs to whoever asked for it. Without this check, the person who started the
    first run could approve their own answer there as if they were a second reviewer.
    """
    db, run = object_session(result), result.run
    while run.created_by != user_id:
        parent = db.get(Result, run.parent_result_id) if db and run.parent_result_id else None
        if parent is None:
            return False
        run = parent.run
    return True


# --- Test cases ---------------------------------------------------------------------------


def save_case(
    db: Db,
    user: User,
    project_id: str,
    *,
    name: str,
    prompt: str,
    context: str = "",
    reference: str = "",
    constraints: dict[str, Any] | None = None,
) -> TestCase:
    require(user, Role.EVALUATOR)
    project = projects.get(db, user, project_id)
    name = name.strip()
    if not 1 <= len(name) <= 160:
        raise Invalid("Enter a test case name of up to 160 characters.")
    _check(Item(prompt=prompt, response="-", passages=[{"text": context}], reference=reference))
    case = TestCase(
        project_id=project.id,
        name=name,
        prompt=prompt.strip(),
        context=context.strip(),
        reference=reference.strip(),
        constraints=parse_constraints(constraints or {}),
    )
    db.add(case)
    db.flush()
    audit.record(
        db,
        user,
        "test_case.created",
        entity="test_case",
        entity_id=case.id,
        project_id=project.id,
        name=name,
    )
    return case


def cases(db: Db, user: User, project_id: str) -> list[TestCase]:
    project = projects.get(db, user, project_id)
    query = select(TestCase).where(TestCase.project_id == project.id)
    return list(db.scalars(query.order_by(TestCase.created_at)))


def delete_case(db: Db, user: User, case_id: str) -> TestCase:
    require(user, Role.EVALUATOR)
    query = select(TestCase).where(
        TestCase.id == case_id, TestCase.project_id.in_(projects.visible_ids(user))
    )
    case = db.scalar(query)
    if case is None:
        raise NotFound("Test case not found.")
    audit.record(
        db,
        user,
        "test_case.deleted",
        entity="test_case",
        entity_id=case.id,
        project_id=case.project_id,
        name=case.name,
    )
    db.delete(case)
    return case


def comparison_items(chosen: list[TestCase], targets: list[str]) -> list[Item]:
    """Every chosen model gets exactly the same cases."""
    items = []
    for case in chosen:
        for target in dict.fromkeys(targets):
            provider, _, model = target.partition("/")
            items.append(
                Item(
                    prompt=case.prompt,
                    passages=context_to_passages(case.context),
                    reference=case.reference,
                    constraints=case.constraints,
                    case_name=case.name,
                    provider=provider,
                    model=model,
                    generate=True,
                )
            )
    return items


# --- Execution ----------------------------------------------------------------------------

_pool: ThreadPoolExecutor | None = None


def submit(run_id: str) -> None:
    global _pool
    if _pool is None:
        _pool = ThreadPoolExecutor(get_settings().worker_threads, thread_name_prefix="runs")
    _pool.submit(execute, run_id)


def shutdown() -> None:
    global _pool
    if _pool is not None:
        _pool.shutdown(wait=False, cancel_futures=True)
        _pool = None


def fail_interrupted(db: Db) -> int:
    """On startup, close runs that a previous process left unfinished."""
    unfinished = [RunStatus.QUEUED, RunStatus.RUNNING]
    stuck = list(db.scalars(select(Run).where(Run.status.in_(unfinished))))
    for run in stuck:
        run.status = RunStatus.FAILED
        run.error = "The server stopped before this run finished. Start it again."
        run.finished_at = utcnow()
        db.execute(
            update(Result)
            .where(Result.run_id == run.id, Result.status == ResultStatus.PENDING)
            .values(status=ResultStatus.FAILED, error="Not evaluated: the run was interrupted.")
        )
    return len(stuck)


def generation_prompt(result: Result) -> str:
    """The text a model is sent. Rules are included so that they can fairly be scored."""
    parts = []
    if result.passages:
        listed = "\n\n".join(f"[{i}] {p['text']}" for i, p in enumerate(result.passages, 1))
        parts.append(f"Sources:\n\n{listed}")
    parts.append(result.prompt)
    if rules := describe_constraints(result.constraints):
        parts.append("Requirements:\n" + "\n".join(f"- {r}" for r in rules))
    return "\n\n".join(parts)


def describe_constraints(values: dict[str, Any]) -> list[str]:
    c = Constraints.model_validate(values)
    rules = []
    if c.instructions:
        rules.append(c.instructions)
    if c.max_words:
        rules.append(f"Use at most {c.max_words} words.")
    if c.min_words:
        rules.append(f"Use at least {c.min_words} words.")
    if c.max_sentences:
        rules.append(f"Use at most {c.max_sentences} sentences.")
    rules += [f"Include this exact text: {p}" for p in c.must_include]
    rules += [f"Do not use this text: {p}" for p in c.must_not_include]
    formats = {
        "json": "Reply with valid JSON only.",
        "json_schema": f"Reply only with JSON that matches this schema: {c.json_schema}",
        "bullet_list": "Format the reply as a bullet list.",
        "numbered_list": "Format the reply as a numbered list.",
        "markdown_table": "Format the reply as a Markdown table.",
    }
    if c.format:
        rules.append(formats[c.format])
    return rules


def execute(run_id: str) -> None:
    """Work through a run. Each result is saved as soon as it is ready."""
    try:
        with session_scope() as db:
            run = db.get_one(Run, run_id)
            run.status = RunStatus.RUNNING
            config = run.config
            result_ids = [r.id for r in run.results if r.status == ResultStatus.PENDING]
        for result_id in result_ids:
            _execute_result(result_id, config)
        with session_scope() as db:
            run = db.get_one(Run, run_id)
            run.status = RunStatus.COMPLETED
            run.finished_at = utcnow()
            audit.record(
                db,
                None,
                "run.completed",
                entity="run",
                entity_id=run.id,
                project_id=run.project_id,
                failed=sum(r.status == ResultStatus.FAILED for r in run.results),
            )
    except Exception:
        logger.exception("run_failed", extra={"run_id": run_id})
        with session_scope() as db:
            run = db.get_one(Run, run_id)
            run.status = RunStatus.FAILED
            run.error = "An internal error stopped this run. Details are in the server log."
            run.finished_at = utcnow()
            for result in run.results:
                if result.status == ResultStatus.PENDING:
                    result.status = ResultStatus.FAILED
                    result.error = "Not evaluated: the run stopped early."


def _execute_result(result_id: str, config: dict[str, Any]) -> None:
    # No transaction stays open during model calls: SQLite allows one writer at a time.
    with session_scope() as db:
        result = db.get_one(Result, result_id)
        db.expunge(result)
    completion: Completion | None = None
    if result.generate:
        system = config.get("system_prompt") or (RAG_SYSTEM if result.passages else "")
        try:
            completion = get_provider(result.provider).complete(
                model=result.model,
                system=system,
                turns=[Turn("user", generation_prompt(result))],
            )
        except ProviderError as exc:
            logger.warning(
                "generation_failed",
                extra={"result_id": result_id, "kind": exc.kind, "status": exc.status},
            )
            with session_scope() as db:
                row = db.get_one(Result, result_id)
                row.status, row.error = ResultStatus.FAILED, str(exc)
            return
    item = EvalInput(
        question=result.prompt,
        response=completion.text if completion else result.response,
        passages=[p["text"] for p in result.passages],
        reference=result.reference,
        constraints=result.constraints,
        trace=result.trace,
    )
    judge: dict[str, Any] = {}
    if config["evaluator"] != LOCAL:
        provider, _, model = config["evaluator"].partition("/")
        judge = {"judge_provider": get_provider(provider), "judge_model": model}
    outcome = evaluate(item, config["metrics"], threshold=config["threshold"], **judge)
    with session_scope() as db:
        row = db.get_one(Result, result_id)
        if completion:
            row.response = completion.text
            row.latency_ms = completion.latency_ms
            row.input_tokens = completion.input_tokens
            row.output_tokens = completion.output_tokens
            row.finish_reason = completion.finish_reason
            row.cost_usd = estimate_cost(row.provider, row.model, completion)
        _store(row, outcome)


def _store(row: Result, outcome: Outcome) -> None:
    row.status = ResultStatus.INCOMPLETE if outcome.incomplete else ResultStatus.COMPLETED
    row.quality_score = outcome.quality_score
    row.retrieval_score = outcome.retrieval_score
    row.passed = outcome.passed
    row.verdict_reasons = outcome.reasons
    row.risk_level = outcome.risk_level
    row.metrics = [
        MetricScore(
            ordinal=i,
            metric=m.metric,
            status=m.status,
            score=m.score,
            method=m.method,
            explanation=m.explanation,
            evidence=m.evidence,
        )
        for i, m in enumerate(outcome.metrics)
    ]
    row.flags = [
        RiskFlag(
            ordinal=i,
            category=f.category,
            severity=f.severity,
            basis=f.basis,
            summary=f.summary,
            evidence=f.evidence,
        )
        for i, f in enumerate(outcome.flags)
    ]
    safeguard.assess(row)
