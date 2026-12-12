"""The review queue, lists, filters and charts added with the redesign."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from sentinel.db.models import AuditEvent, MetricScore, Result, Run, User
from sentinel.db.session import session_scope
from sentinel.services import stats
from sentinel.web import charts
from tests.conftest import openai_reply


@pytest.fixture
def admin(web, make_user):
    user = make_user()
    web.sign_in(user)
    return user


@pytest.fixture
def project(admin, make_project):
    return make_project(admin)


def one(query):
    with session_scope() as db:
        return db.scalar(query)


def evaluate(web, project, name, response="Hello there.", **form):
    data = {
        "project_id": project,
        "name": name,
        "question": f"{name}?",
        "response": response,
        "metrics": ["safety", "instruction_following"],
    }
    assert web.post("/evaluate", {**data, **form}).status_code == 200


# --- Review queue -------------------------------------------------------------------------


def test_review_moves_to_the_next_answer(web, project):
    evaluate(web, project, "Good", min_words="1")
    evaluate(web, project, "Bad", min_words="50")
    page = web.get("/review").text
    assert "Review queue <b>(2)</b>" in page
    assert page.index("Bad") < page.index("Good")  # the lowest score comes first

    worst = one(select(Result.id).where(Result.case_name == "Bad"))
    back = "/review?status=unreviewed"
    page = web.post(
        f"/results/{worst}/review", {"decision": "rejected", "comment": "Too short", "back": back}
    )
    assert "/review" in str(page.url)
    assert "Review queue <b>(1)</b>" in page.text and "Rejected <b>(1)</b>" in page.text
    assert "Showing the next answer" in page.text


def test_review_needs_a_comment_and_keeps_the_answer_open(web, project):
    evaluate(web, project, "Case")
    result = one(select(Result.id))
    page = web.post(
        f"/results/{result}/review",
        {"decision": "rejected", "back": "/review?status=unreviewed"},
    )
    assert f"item={result}" in str(page.url)
    assert one(select(Result.review_status)) == "unreviewed"


@pytest.mark.parametrize(
    "back", ["https://evil.example/review?", "//evil.example", "/settings", "javascript:alert(1)"]
)
def test_review_never_returns_to_another_address(web, project, back):
    evaluate(web, project, "Case")
    result = one(select(Result.id))
    page = web.post(f"/results/{result}/review", {"decision": "approved", "back": back})
    assert page.url.host == "testserver" and page.url.path == f"/results/{result}"


def test_review_search_and_risk_filter(web, project):
    evaluate(web, project, "Refund")
    evaluate(web, project, "Card", response="Use card 4111 1111 1111 1111.")
    page = web.get("/review?q=refund").text
    assert "1 shown" in page and "Refund?" in page
    page = web.get("/review?risk=high").text
    assert "1 shown" in page and "Card?" in page
    assert "No answers" in web.get("/review?q=nothing-like-this").text


def test_a_viewer_sees_the_queue_but_not_the_buttons(web, project, make_user, make_project):
    viewer = make_user("viewer")
    with session_scope() as db:
        shared = make_project(db.scalar(select(User)), "Shared", [viewer])
    evaluate(web, shared, "Case")
    result = one(select(Result.id))
    web.sign_in(viewer)
    page = web.get("/review").text
    assert "Case?" in page and 'value="approved"' not in page
    reply = web.post(f"/results/{result}/review", {"decision": "approved"})
    assert reply.status_code == 403
    assert one(select(Result.review_status)) == "unreviewed"


# --- Lists and filters --------------------------------------------------------------------


def test_runs_search_and_status(web, project):
    evaluate(web, project, "Refund")
    evaluate(web, project, "Delivery", model="bot-two")
    for query, found in [
        ("q=refund", {"Refund"}),
        ("q=bot-two", {"Delivery"}),
        ("q=%25", set()),  # a wildcard is ordinary text
        ("status=completed", {"Refund", "Delivery"}),
        ("status=active", set()),
        ("status=failed", set()),
    ]:
        page = web.get(f"/runs?{query}").text
        assert set(re.findall(r'<a [^>]*href="/runs/\w+"[^>]*>(\w+)</a>', page)) == found, query


def test_audit_log_dates_include_the_whole_last_day(web, admin):
    with session_scope() as db:
        db.add(
            AuditEvent(
                action="project.created",
                actor_id=admin.id,
                at=datetime(2026, 3, 5, 23, 59, tzinfo=UTC),
            )
        )
    assert "5 Mar 2026" in web.get("/audit?start=2026-03-05&end=2026-03-05").text
    assert "5 Mar 2026" not in web.get("/audit?start=2026-03-06").text
    assert "5 Mar 2026" not in web.get("/audit?end=2026-03-04").text


def test_dashboard_dates_filter_the_figures(web, project):
    evaluate(web, project, "Case")
    today = datetime.now(UTC).date()
    assert "1 response evaluated" in web.get(f"/?start={today - timedelta(days=1)}").text
    assert "1 response evaluated" not in web.get(f"/?end={today - timedelta(days=2)}").text


def test_metrics_by_model_is_the_average_of_stored_scores(web, admin, project):
    evaluate(web, project, "One", model="a", min_words="1")
    evaluate(web, project, "Two", model="a", min_words="50")
    evaluate(web, project, "Three", model="b", min_words="1")
    with session_scope() as db:
        table = stats.metrics_by_model(db, db.get(User, admin.id), stats.Filters())
        stored = db.execute(
            select(Result.model, MetricScore.metric, func.avg(MetricScore.score), func.count())
            .join(MetricScore, MetricScore.result_id == Result.id)
            .where(MetricScore.score.is_not(None))
            .group_by(Result.model, MetricScore.metric)
        ).all()
    assert len(stored) == 4
    for model, metric, average, count in stored:
        assert table[metric][f"External: {model}"] == (pytest.approx(average), count)


# --- Playground ---------------------------------------------------------------------------


@pytest.mark.models
def test_playground_answer_can_be_evaluated(web, project, compatible):
    compatible.replies = [(200, openai_reply("Paris is the capital of France.")), (500, {})]
    form = {"project_id": project, "target": "compatible/small", "message": "Capital of France?"}
    page = web.post("/playground", form)
    chat = page.url.path
    web.post(chat, {"message": "And Spain?"})  # this one fails

    page = web.post(f"{chat}/evaluate", {"ordinal": "1"})
    assert page.url.path.startswith("/runs/")
    with session_scope() as db:
        result = db.scalar(select(Result))
        assert (result.prompt, result.response) == (
            "Capital of France?",
            "Paris is the capital of France.",
        )
        assert (result.provider, result.model) == ("compatible", "small")

    for ordinal in ("0", "3", "99", "-1", "x", ""):  # a question, a failed answer, nonsense
        assert web.post(f"{chat}/evaluate", {"ordinal": ordinal}).status_code == 404
    assert one(select(func.count()).select_from(Run)) == 1


# --- Charts -------------------------------------------------------------------------------


def test_donut_shares_add_up_and_the_total_is_shown():
    svg = charts.donut({"high": 1, "none": 3}, "Risk")
    arcs = [float(x) for x in re.findall(r'stroke-dasharray="([\d.]+) ', svg)]
    assert arcs[1] / arcs[0] == pytest.approx(3, abs=0.2)
    assert ">4</text>" in svg and "High: 1 of 4" in svg
    assert "part-" not in charts.donut({}, "Risk")  # nothing is drawn for no data


def test_columns_show_the_value_and_never_invent_one():
    svg = charts.columns([("<b>one</b>", 0.5), ("two", None)], "Quality")
    assert ">0.50</text>" in svg and "n/a" in svg
    assert "<b>" not in svg and "&lt;b&gt;" in svg
    assert ">50%</text>" in charts.columns([("one", 0.5)], "Pass rate", percent=True)
