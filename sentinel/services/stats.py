"""Dashboard, comparison and risk figures. Every number is computed from stored results."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.orm import Session as Db
from sqlalchemy.orm import defer, selectinload

from sentinel.db.models import (
    MetricScore,
    Result,
    ResultStatus,
    ReviewStatus,
    RiskFlag,
    Run,
    RunStatus,
    User,
)
from sentinel.services import projects, safeguard

EXTERNAL = "External"  # answers produced outside SENTINEL AI
PAGE_SIZE = 25
_TEXTS = (
    Result.prompt,
    Result.passages,
    Result.reference,
    Result.constraints,
    Result.trace,
    Result.response,
    Result.verdict_reasons,
)


@dataclass(frozen=True)
class Filters:
    data: str = "real"  # "real" or "sample"; the two are never mixed
    project_id: str = ""
    model: str = ""
    status: str = ""  # passed | needs_review | failed | no_verdict | error
    start: date | None = None
    end: date | None = None


def model_key(result: Result) -> str:
    if result.provider:
        return f"{result.provider}/{result.model}"
    return f"{EXTERNAL}: {result.model}" if result.model else f"{EXTERNAL}: no label"


def verdict(result: Result) -> str:
    """What to show. `result.passed` keeps the evaluator's own answer and never changes."""
    if result.status == ResultStatus.PENDING:
        return "pending"
    if result.status == ResultStatus.FAILED:
        return "error"
    if result.passed is None:
        return "no_verdict"
    if not result.passed:
        return "failed"
    if result.held:  # a score cannot settle this, only a person can
        return "failed" if result.review_status == ReviewStatus.REJECTED else "needs_review"
    return "passed"


def has_runs(db: Db, user: User, *, sample: bool) -> bool:
    query = select(func.count(Run.id)).where(
        Run.project_id.in_(projects.visible_ids(user)), Run.is_sample.is_(sample)
    )
    return bool(db.scalar(query))


def resolve_data(db: Db, user: User, wanted: str) -> str:
    """Real results by default; sample data only until there is something real to show."""
    if wanted in ("real", "sample"):
        return wanted
    if not has_runs(db, user, sample=False) and has_runs(db, user, sample=True):
        return "sample"
    return "real"


def _scoped(user: User, f: Filters) -> Select[Result]:
    query = (
        select(Result)
        .join(Run)
        .options(
            selectinload(Result.run).selectinload(Run.project),
            # Long texts are not needed for figures, and reading them is slow.
            *(defer(column) for column in _TEXTS),
        )
        .where(
            Run.project_id.in_(projects.visible_ids(user)),
            Run.is_sample.is_(f.data == "sample"),
            Result.status != ResultStatus.PENDING,
        )
        .order_by(Run.created_at, Result.ordinal)
    )
    if f.project_id:
        query = query.where(Run.project_id == f.project_id)
    if f.start:
        query = query.where(Run.created_at >= datetime.combine(f.start, time.min, UTC))
    if f.end:
        after = datetime.combine(f.end + timedelta(days=1), time.min, UTC)
        query = query.where(Run.created_at < after)
    return query


def mean(values: Iterable[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def model_rows(results: list[Result]) -> list[dict[str, Any]]:
    """One row per model. Missing measurements stay None and are never estimated."""
    groups: dict[str, list[Result]] = defaultdict(list)
    for result in results:
        groups[model_key(result)].append(result)
    rows = []
    for key, group in sorted(groups.items()):
        judged = [v for r in group if (v := verdict(r)) in ("passed", "failed")]
        costs = [r.cost_usd for r in group if r.status != ResultStatus.FAILED]
        known = [c for c in costs if c is not None]
        rows.append(
            {
                "model": key,
                "results": len(group),
                "judged": len(judged),
                "pass_rate": mean(float(v == "passed") for v in judged),
                "quality": mean(r.quality_score for r in group),
                "latency_ms": mean(r.latency_ms for r in group),
                # A total is shown only when every answered call has a cost.
                "cost_usd": sum(known) if known and len(known) == len(costs) else None,
                "needs_review": sum(verdict(r) == "needs_review" for r in group),
                "high_risk": sum(r.risk_level == "high" for r in group),
                "errors": sum(r.status == ResultStatus.FAILED for r in group),
            }
        )
    return rows


def _trend(results: list[Result]) -> tuple[str, list[dict[str, Any]]]:
    """Average quality per day, or per run while there is only one day of data."""
    by_day: dict[date, list[float]] = defaultdict(list)
    by_run: dict[str, list[float]] = defaultdict(list)
    names: dict[str, str] = {}
    for r in results:
        if r.quality_score is not None:
            by_day[r.run.created_at.date()].append(r.quality_score)
            by_run[r.run_id].append(r.quality_score)
            names[r.run_id] = r.run.name
    if len(by_day) > 1:
        labelled = [(day.strftime("%d %b"), v) for day, v in sorted(by_day.items())]
        unit = "day"
    else:
        labelled = [(names[key], v) for key, v in by_run.items()]
        unit = "run"
    points = [{"label": name, "value": sum(v) / len(v), "n": len(v)} for name, v in labelled]
    return unit, points[-30:]


def _scores(db: Db, result_ids: list[str]) -> Iterator[tuple[str, str, float]]:
    """Every stored score of these results, in batches that fit in one SQLite statement."""
    for i in range(0, len(result_ids), 10_000):
        query = select(MetricScore.result_id, MetricScore.metric, MetricScore.score).where(
            MetricScore.result_id.in_(result_ids[i : i + 10_000]), MetricScore.score.is_not(None)
        )
        for result_id, metric, score in db.execute(query):
            yield result_id, metric, float(score or 0)


def dashboard(db: Db, user: User, f: Filters) -> dict[str, Any]:
    everything = list(db.scalars(_scoped(user, f)))
    results = [
        r
        for r in everything
        if (not f.model or model_key(r) == f.model) and (not f.status or verdict(r) == f.status)
    ]
    verdicts = Counter(verdict(r) for r in results)
    judged = verdicts["passed"] + verdicts["failed"]
    answered = [r for r in results if r.status != ResultStatus.FAILED]
    by_run = {r.run_id: r.run for r in results}
    unit, trend = _trend(results)
    scores: dict[str, list[float]] = defaultdict(list)
    for _, metric, score in _scores(db, [r.id for r in results]):
        scores[metric].append(score)
    return {
        "runs": len(by_run),
        "results": len(results),
        "verdicts": verdicts,
        "judged": judged,
        "pass_rate": verdicts["passed"] / judged if judged else None,
        "quality": mean(r.quality_score for r in results),
        "trend": trend,
        "trend_unit": unit,
        "risk": Counter(r.risk_level for r in answered),
        "answered": len(answered),
        "models": model_rows(results),
        "model_names": sorted({model_key(r) for r in everything}),
        "metrics": {metric: (sum(v) / len(v), len(v)) for metric, v in scores.items()},
        "recent": sorted(by_run.values(), key=lambda run: run.created_at, reverse=True)[:6],
        "held": sum(safeguard.waiting(r) for r in answered),
        "awaiting_review": sum(r.review_status == "unreviewed" for r in answered),
    }


def metrics_by_model(db: Db, user: User, f: Filters) -> dict[str, dict[str, tuple[float, int]]]:
    """Average stored score and count, for each metric and response set."""
    models = {r.id: model_key(r) for r in db.scalars(_scoped(user, f))}
    groups: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for result_id, metric, score in _scores(db, list(models)):
        groups[metric][models[result_id]].append(score)
    return {
        metric: {model: (sum(v) / len(v), len(v)) for model, v in by_model.items()}
        for metric, by_model in groups.items()
    }


def runs_page(
    db: Db,
    user: User,
    *,
    data: str,
    project_id: str = "",
    status: str = "",
    search: str = "",
    page: int = 1,
) -> tuple[list[Run], bool]:
    query = (
        select(Run)
        .options(selectinload(Run.results), selectinload(Run.project))
        .where(Run.project_id.in_(projects.visible_ids(user)), Run.is_sample.is_(data == "sample"))
        .order_by(Run.created_at.desc())
    )
    if project_id:
        query = query.where(Run.project_id == project_id)
    if status == "active":
        query = query.where(Run.status.in_((RunStatus.QUEUED, RunStatus.RUNNING)))
    elif status:
        query = query.where(Run.status == status)
    if text := search.strip():
        hit = Run.results.any(
            or_(
                Result.case_name.icontains(text, autoescape=True),
                Result.model.icontains(text, autoescape=True),
            )
        )
        query = query.where(or_(Run.name.icontains(text, autoescape=True), hit))
    rows = list(db.scalars(query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)))
    return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE


def run_summary(run: Run) -> dict[str, Any]:
    counts = Counter(verdict(r) for r in run.results)
    return {
        "total": len(run.results),
        "done": len(run.results) - counts["pending"],
        "passed": counts["passed"],
        "failed": counts["failed"],
        "judged": counts["passed"] + counts["failed"],
        "errors": counts["error"],
        "no_verdict": counts["no_verdict"],
        "needs_review": counts["needs_review"],
        "held": sum(safeguard.waiting(r) for r in run.results),
        "high_stakes": sum(bool(r.high_stakes) for r in run.results),
        "quality": mean(r.quality_score for r in run.results),
        "retrieval": mean(r.retrieval_score for r in run.results),
        "flags": Counter(f.severity for r in run.results for f in r.flags),
        "reviews": Counter(r.review_status for r in run.results),
    }


def flags_page(
    db: Db,
    user: User,
    *,
    data: str,
    project_id: str = "",
    severity: str = "",
    category: str = "",
    verification: str = "",
    page: int = 1,
) -> dict[str, Any]:
    scope: list[ColumnElement[bool]] = [
        Run.project_id.in_(projects.visible_ids(user)),
        Run.is_sample.is_(data == "sample"),
    ]
    if project_id:
        scope.append(Run.project_id == project_id)

    def count_by(column: Any) -> Counter[str]:
        query = select(column, func.count()).select_from(RiskFlag).join(Result).join(Run)
        rows = db.execute(query.where(*scope).group_by(column)).all()
        return Counter({str(value): count for value, count in rows})

    query = select(RiskFlag).join(Result).join(Run).where(*scope)
    for column, value in (
        (RiskFlag.severity, severity),
        (RiskFlag.category, category),
        (RiskFlag.verification, verification),
    ):
        if value:
            query = query.where(column == value)
    query = query.order_by(Run.created_at.desc(), Result.ordinal, RiskFlag.ordinal)
    rows = list(db.scalars(query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)))
    by_category = count_by(RiskFlag.category)
    return {
        "flags": rows[:PAGE_SIZE],
        "more": len(rows) > PAGE_SIZE,
        "total": sum(by_category.values()),
        "by_category": by_category,
        "by_severity": count_by(RiskFlag.severity),
        "by_verification": count_by(RiskFlag.verification),
    }
