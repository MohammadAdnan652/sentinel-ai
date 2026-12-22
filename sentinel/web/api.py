"""JSON API. Authentication is by bearer token only, so browser cookies have no effect here."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict, Field

from sentinel.config import get_settings
from sentinel.db.models import Fact, Result, Run, User
from sentinel.engine import connections
from sentinel.engine.agent import Step
from sentinel.engine.constraints import Constraints
from sentinel.engine.evaluator import METRICS
from sentinel.errors import AppError
from sentinel.security import find_api_user, limiter
from sentinel.services import brain, documents, projects, runs, safeguard, stats
from sentinel.web.deps import DbDep, Page


class Unauthorized(AppError):
    status = 401


def api_user(db: DbDep, authorization: Annotated[str, Header()] = "") -> User:
    scheme, _, token = authorization.partition(" ")
    user = find_api_user(db, token) if scheme.lower() == "bearer" and token else None
    if user is None:
        raise Unauthorized("Send a valid API token as: Authorization: Bearer <token>")
    return user


ApiUser = Annotated[User, Depends(api_user)]
router = APIRouter(prefix="/api/v1", tags=["SENTINEL AI"])


class EvaluationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=runs.MAX_PROMPT)
    response: str = Field(min_length=1, max_length=runs.MAX_RESPONSE)
    passages: list[str] = Field(default_factory=list, max_length=50)
    reference: str = Field("", max_length=runs.MAX_REFERENCE)
    constraints: Constraints = Field(default_factory=Constraints)  # type: ignore[arg-type]
    trace: list[Step] = Field(default_factory=list, max_length=200)
    case: str = Field("", max_length=160)
    model: str = Field("", max_length=120, description="A label for what produced the response")
    latency_ms: int | None = Field(None, ge=0)
    high_stakes: list[Literal["medical", "legal", "financial"]] = Field(
        default_factory=list, max_length=3, description="Topics you know apply. Others are detected"
    )


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    name: str = Field("API evaluation", min_length=1, max_length=160)
    items: list[EvaluationItem] = Field(min_length=1, max_length=runs.MAX_RESULTS)
    metrics: list[str] | None = None
    threshold: float = Field(0.7, ge=0, le=1)
    evaluator: str = runs.LOCAL


def result_json(r: Result) -> dict[str, Any]:
    return {
        "id": r.id,
        "case": r.case_name,
        "model": stats.model_key(r),
        "verdict": stats.verdict(r),
        "reasons": r.verdict_reasons,
        "quality_score": r.quality_score,
        "retrieval_score": r.retrieval_score,
        "risk_level": r.risk_level,
        "review_status": r.review_status,
        **safeguard.as_json(r),
        "error": r.error,
        "metrics": [
            {
                "metric": m.metric,
                "status": m.status,
                "score": m.score,
                "method": m.method,
                "explanation": m.explanation,
                "evidence": m.evidence,
            }
            for m in r.metrics
        ],
        "flags": [
            {
                "category": f.category,
                "severity": f.severity,
                "basis": f.basis,
                "summary": f.summary,
                "evidence": f.evidence,
                "verification": f.verification,
            }
            for f in r.flags
        ],
    }


def run_json(run: Run, *, results: bool = False) -> dict[str, Any]:
    s = stats.run_summary(run)
    out: dict[str, Any] = {
        "id": run.id,
        "name": run.name,
        "project_id": run.project_id,
        "status": run.status,
        "synthetic_data": run.is_sample,
        "created_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "error": run.error,
        "summary": {
            k: s[k]
            for k in (
                "total",
                "done",
                "passed",
                "needs_review",
                "failed",
                "no_verdict",
                "errors",
                "quality",
            )
        },
    }
    if results:
        out["results"] = [result_json(r) for r in run.results]
    return out


@router.get("/metrics")
def list_metrics(_user: ApiUser) -> list[dict[str, Any]]:
    return [
        {"key": m.key, "label": m.label, "group": m.group, "summary": m.summary, "weight": m.weight}
        for m in METRICS.values()
    ]


@router.get("/projects")
def list_projects(user: ApiUser, db: DbDep) -> list[dict[str, Any]]:
    return [
        {"id": p.id, "name": p.name, "synthetic_data": p.is_sample}
        for p in projects.visible(db, user)
    ]


@router.post("/evaluations", status_code=202)
def create_evaluation(body: EvaluationRequest, user: ApiUser, db: DbDep) -> dict[str, Any]:
    """Queue an evaluation of responses you already have. Poll the run for the outcome."""
    limiter.hit(f"evaluate:{user.id}", get_settings().rate_limit_evaluate)
    values: dict[str, Any] = {"threshold": body.threshold, "evaluator": body.evaluator}
    if body.metrics is not None:
        values["metrics"] = body.metrics
    items = [
        runs.Item(
            prompt=i.question,
            response=i.response,
            passages=[{"text": p, "source": f"Passage {n}"} for n, p in enumerate(i.passages, 1)],
            reference=i.reference,
            constraints=i.constraints.compact(),
            trace=[s.model_dump() for s in i.trace],
            case_name=i.case,
            model=i.model,
            latency_ms=i.latency_ms,
            high_stakes=list(i.high_stakes),
        )
        for i in body.items
    ]
    run = runs.create(
        db,
        user,
        body.project_id,
        name=body.name,
        kind="api",
        items=items,
        config=runs.parse_config(values),
    )
    db.commit()
    runs.submit(run.id)
    return run_json(run)


@router.get("/runs")
def list_runs(
    user: ApiUser, db: DbDep, project_id: str = "", synthetic: bool = False, page: Page = 1
) -> dict[str, Any]:
    data = "sample" if synthetic else "real"
    rows, more = stats.runs_page(db, user, data=data, project_id=project_id, page=page)
    return {"runs": [run_json(r) for r in rows], "more": more}


@router.get("/runs/{run_id}")
def get_run(run_id: str, user: ApiUser, db: DbDep) -> dict[str, Any]:
    return run_json(runs.get(db, user, run_id), results=True)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    question: str = Field(min_length=1, max_length=4_000)
    model: str = Field(description="A configured model, as provider/model")


@router.post("/ask")
def ask(body: Question, user: ApiUser, db: DbDep) -> dict[str, Any]:
    """Answer from the project's documents and connections. Every sentence is checked."""
    db.commit()  # no transaction stays open while the model answers
    return answer_json(brain.ask(user, body.project_id, body.question, body.model))


def answer_json(answer: brain.Answer) -> dict[str, Any]:
    out = asdict(answer)
    for source in out["sources"]:
        del source["passage"]  # the quote or text is enough to show where it came from
    return out


@router.get("/connections")
def list_connections(
    project_id: str, user: ApiUser, db: DbDep, about: str = "", hops: int = 1
) -> list[dict[str, Any]]:
    """What the documents say is connected, all of it or around one name."""
    return connections_json(brain.facts(db, user, project_id), about, hops)


def connections_json(found: list[Fact], about: str, hops: int) -> list[dict[str, Any]]:
    old = connections.outdated(found)
    if about.strip():
        links = connections.connected(found, {connections.key(about)}, hops=min(max(hops, 1), 3))
        found = [fact for fact, _ in links]
    return [
        {
            "subject": f.subject,
            "relation": f.relation,
            "object": f.object,
            "quote": f.quote,
            "document": f.document.filename,
            "outdated": f.relation != connections.REPLACES
            and bool({connections.key(f.subject), connections.key(f.object)} & old),
        }
        for f in found
    ]


@router.get("/search")
def search(project_id: str, question: str, user: ApiUser, db: DbDep, top_k: int = 4) -> list[Any]:
    """Semantic search over a project's documents."""
    limiter.hit(f"evaluate:{user.id}", get_settings().rate_limit_evaluate)
    found = documents.search(db, user, project_id, question, top_k=top_k)
    return [vars(p) for p in found]
