"""Human review of results and risk flags."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session as Db

from sentinel.db.models import (
    Result,
    ResultStatus,
    Review,
    ReviewStatus,
    RiskFlag,
    Role,
    Run,
    User,
    utcnow,
)
from sentinel.errors import Invalid, NotFound
from sentinel.security import require
from sentinel.services import audit, projects, runs, safeguard

DECISIONS = {ReviewStatus.APPROVED, ReviewStatus.REJECTED, ReviewStatus.REEVALUATE}
FINISHED = (ResultStatus.COMPLETED, ResultStatus.INCOMPLETE)
PAGE_SIZE = 25


def decide(
    db: Db,
    user: User,
    result_id: str,
    decision: str,
    comment: str,
    *,
    specialist: bool = False,
) -> tuple[Review, Run | None]:
    """Record a decision. Asking for re-evaluation also creates the new run."""
    require(user, Role.REVIEWER)
    result = runs.get_result(db, user, result_id)
    comment = comment.strip()
    if decision not in DECISIONS:
        raise Invalid("Choose approve, reject or re-evaluate.")
    if result.status not in FINISHED:
        raise Invalid("Only a finished evaluation can be reviewed.")
    if decision != ReviewStatus.APPROVED and not comment:
        raise Invalid("Add a comment that explains this decision.")
    if result.high_stakes and not comment:
        raise Invalid("This is a high-stakes answer. Explain why you approve it.")
    if len(comment) > 4_000:
        raise Invalid("Comments can have up to 4,000 characters.")
    review = Review(
        result_id=result.id,
        reviewer_id=user.id,
        decision=decision,
        comment=comment,
        self_review=runs.started_by(result, user.id),
        specialist=specialist and bool(result.high_stakes),
    )
    result.reviews.append(review)
    db.flush()
    previous, result.review_status = result.review_status, decision
    safeguard.refresh(result)
    audit.record(
        db,
        user,
        "result.reviewed",
        entity="result",
        entity_id=result.id,
        project_id=result.run.project_id,
        decision=str(decision),
        previous=str(previous),
        self_review=review.self_review,
        **({"high_stakes": safeguard.topics(result)} if result.high_stakes else {}),
    )
    new_run = _rerun(db, user, result) if decision == ReviewStatus.REEVALUATE else None
    db.flush()
    return review, new_run


def _rerun(db: Db, user: User, result: Result) -> Run:
    """Evaluate the same response again, with the same settings."""
    saved: dict[str, Any] = result.run.config
    keys = ("metrics", "threshold", "evaluator", "system_prompt")
    config = runs.parse_config({k: saved[k] for k in keys})
    item = runs.Item(
        prompt=result.prompt,
        response=result.response,
        passages=result.passages,
        reference=result.reference,
        constraints=result.constraints,
        trace=result.trace,
        case_name=result.case_name,
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        cost_usd=result.cost_usd,
        high_stakes=[t["domain"] for t in result.high_stakes if t["basis"] == "declared"],
    )
    return runs.create(
        db,
        user,
        result.run.project_id,
        name=f"Re-evaluation: {result.case_name or result.run.name}"[:160],
        kind="reevaluation",
        items=[item],
        config=config,
        parent_result_id=result.id,
    )


def verify_flag(db: Db, user: User, flag_id: str, verdict: str) -> RiskFlag:
    """Turn a warning into a confirmed or dismissed finding, or undo that."""
    require(user, Role.REVIEWER)
    if verdict not in {"confirmed", "dismissed", "unverified"}:
        raise Invalid("Choose confirm, dismiss or undo.")
    query = (
        select(RiskFlag)
        .join(Result)
        .join(Run)
        .where(RiskFlag.id == flag_id, Run.project_id.in_(projects.visible_ids(user)))
    )
    flag = db.scalar(query)
    if flag is None:
        raise NotFound("Risk flag not found.")
    previous, flag.verification = flag.verification, verdict
    undo = verdict == "unverified"
    flag.verified_by = None if undo else user.id
    flag.verified_at = None if undo else utcnow()
    safeguard.refresh(flag.result)
    audit.record(
        db,
        user,
        "risk_flag.verified",
        entity="risk_flag",
        entity_id=flag.id,
        project_id=flag.result.run.project_id,
        category=flag.category,
        verdict=verdict,
        previous=previous,
    )
    return flag


def counts(db: Db, user: User, project_id: str = "") -> Counter[str]:
    """How many finished results have each review status."""
    query = (
        select(Result.review_status, func.count())
        .join(Run)
        .where(Run.project_id.in_(projects.visible_ids(user)), Result.status.in_(FINISHED))
        .group_by(Result.review_status)
    )
    if project_id:
        query = query.where(Run.project_id == project_id)
    return Counter({status: count for status, count in db.execute(query).all()})


def queue(
    db: Db,
    user: User,
    *,
    status: str = "unreviewed",
    project_id: str = "",
    risk: str = "",
    held: bool = False,
    search: str = "",
    page: int = 1,
) -> tuple[list[Result], bool]:
    """Results for a person to look at: those that must be checked, then the worst."""
    query = (
        select(Result)
        .join(Run)
        .where(Run.project_id.in_(projects.visible_ids(user)), Result.status.in_(FINISHED))
        .order_by(
            Result.held.desc(),
            Result.passed.is_(True),
            Result.quality_score,
            Run.created_at.desc(),
            Result.id,
        )
    )
    if status:
        query = query.where(Result.review_status == status)
    if project_id:
        query = query.where(Run.project_id == project_id)
    if held:
        query = query.where(Result.held, Result.review_status != ReviewStatus.REJECTED)
    if risk:
        query = query.where(Result.risk_level == risk)
    if text := search.strip():
        columns = (Result.case_name, Result.prompt, Result.response, Result.model)
        query = query.where(or_(*(c.icontains(text, autoescape=True) for c in columns)))
    rows = list(db.scalars(query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)))
    return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE
