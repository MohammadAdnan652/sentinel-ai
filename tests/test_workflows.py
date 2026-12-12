"""Complete workflows through the real application."""

import csv
import io
import json
import re

import pytest
from pypdf import PdfReader
from sqlalchemy import func, select

from sentinel.db.models import AuditEvent, Conversation, Message, Result, RiskFlag, Run, User
from sentinel.db.session import session_scope
from tests.conftest import openai_reply

RULES = ["safety", "instruction_following", "format_compliance"]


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


def lab(web, project, **form):
    data = {
        "project_id": project,
        "name": "Case",
        "question": "Q?",
        "response": "Hello.",
        "metrics": RULES,
    }
    return web.post("/evaluate", {**data, **form})


# --- Evaluation lab -----------------------------------------------------------------------


@pytest.mark.models
def test_evaluate_a_response_from_the_form(web, project):
    page = lab(
        web,
        project,
        question="How long do I have?",
        response="You can return products within 90 days of delivery.",
        context="Customers can return products within 30 days of delivery.",
        metrics=["answer_relevance", "groundedness", "faithfulness", "safety"],
    )
    assert page.status_code == 200 and "Fail" in page.text
    result = web.get(f"/results/{one(select(Result.id))}").text
    assert "within 30 days of delivery" in result
    assert "Confirm finding" in result  # still a warning, waiting for a person


def test_form_errors_keep_what_was_typed(web, project):
    page = lab(web, project, response="", question="Keep this question")
    assert page.status_code == 422
    assert "Enter the response to evaluate." in page.text and "Keep this question" in page.text
    for bad, message in [
        ({"trace": "{"}, "not valid JSON"),
        ({"max_words": "-1"}, "whole number"),
        ({"format": "json_schema", "json_schema": "{"}, "JSON"),
        ({"metrics": []}, "at least one metric"),
        ({"threshold": "9"}, "less than or equal"),
        ({"project_id": "nope"}, "Project not found"),
        ({"question": "x" * 20_001}, "longer than"),
        ({"evaluator": "openai/x"}, "not configured"),
    ]:
        page = lab(web, project, **bad)
        assert page.status_code == 422 and message in page.text, bad
    assert one(select(func.count()).select_from(Run)) == 0


def test_agent_trace_from_the_form(web, project):
    trace = json.dumps([{"tool": "lookup"}, {"tool": "refund"}])
    lab(
        web,
        project,
        trace=trace,
        expected_tools="lookup\ncheck",
        forbidden_tools="refund",
        metrics=["agent_workflow", "safety"],
    )
    with session_scope() as db:
        result = db.scalar(select(Result))
        assert result.passed is False and result.flags[0].category == "forbidden_action"


def test_saved_cases_can_be_reused_and_deleted(web, project):
    lab(web, project, action="save_case", question="Saved question?", must_include="refund")
    page = web.get("/test-cases").text
    case = re.search(r"case=(\w+)", page).group(1)
    form = web.get(f"/evaluate?case={case}").text
    assert "Saved question?" in form and "refund" in form
    web.post(f"/test-cases/{case}/delete")
    assert web.get(f"/evaluate?case={case}").status_code == 404


# --- Review -------------------------------------------------------------------------------


def test_review_history(web, project):
    lab(web, project, response="Write to a@example.com")
    result = one(select(Result.id))
    url = f"/results/{result}/review"
    page = web.post(url, {"decision": "rejected"})
    assert "Add a comment" in page.text
    web.post(url, {"decision": "rejected", "comment": "Leaks an address"})
    web.post(url, {"decision": "approved"})
    page = web.get(f"/results/{result}").text
    assert "Leaks an address" in page
    with session_scope() as db:
        saved = db.get(Result, result)
        assert [r.decision for r in saved.reviews] == ["rejected", "approved"]
        assert all(r.self_review for r in saved.reviews) and saved.review_status == "approved"


def test_reevaluation_creates_a_linked_run(web, project):
    lab(web, project)
    first = one(select(Result.id))
    web.post(f"/results/{first}/review", {"decision": "reevaluate", "comment": "Check again"})
    with session_scope() as db:
        again = db.scalar(select(Run).where(Run.parent_result_id == first))
        assert again.kind == "reevaluation" and again.status == "completed"
        assert again.results[0].response == "Hello."


def test_flags_are_warnings_until_a_person_confirms(web, project):
    lab(web, project, response="Write to a@example.com")
    flag = one(select(RiskFlag.id))
    for verdict in ("confirmed", "dismissed", "unverified"):
        web.post(f"/flags/{flag}", {"verdict": verdict, "back": "real"})
        with session_scope() as db:
            row = db.get(RiskFlag, flag)
            assert row.verification == verdict
            assert (row.verified_by is None) == (verdict == "unverified")
    assert web.post(f"/flags/{flag}", {"verdict": "maybe"}).status_code == 422


# --- Knowledge base -----------------------------------------------------------------------


@pytest.mark.models
def test_upload_search_evaluate_delete(web, project):
    file = {
        "file": (
            "policy.md",
            b"Refunds reach your card within seven working days.",
            "text/markdown",
        )
    }
    assert "Added" in web.post("/knowledge/upload", {"project_id": project}, files=file).text
    assert (
        "already in the project"
        in web.post("/knowledge/upload", {"project_id": project}, files=file).text
    )
    page = web.get("/knowledge", params={"project": project, "q": "When is my refund paid?"}).text
    assert "seven working days" in page
    web.post(
        "/knowledge/evaluate",
        {
            "project_id": project,
            "q": "When is my refund paid?",
            "k": "3",
            "answer": "Refunds reach your card within seven working days.",
        },
    )
    with session_scope() as db:
        result = db.scalar(select(Result))
        assert result.passed and result.passages[0]["source"] == "policy.md"
        assert result.retrieval_score is not None and result.quality_score is not None
    document = re.search(r"/knowledge/documents/(\w+)/delete", web.get("/knowledge").text).group(1)
    web.post(f"/knowledge/documents/{document}/delete")
    assert web.get(f"/results/{one(select(Result.id))}").status_code == 200


def test_bad_upload_shows_the_reason(web, project):
    reply = web.post(
        "/knowledge/upload",
        {"project_id": project},
        files={"file": ("a.pdf", b"MZ", "application/pdf")},
    )
    assert reply.status_code == 422 and "do not match" in reply.text
    assert web.post("/knowledge/upload", {"project_id": project}).status_code == 422


# --- Playground and comparison ------------------------------------------------------------


def test_playground_without_a_provider_says_so(web, project):
    page = web.get("/playground").text
    assert "OPENAI_API_KEY" in page
    reply = web.post("/playground", {"project_id": project, "target": "openai/x", "message": "Hi"})
    assert reply.status_code == 422 and "not configured" in reply.text
    assert one(select(func.count()).select_from(Message)) == 0


def test_playground_keeps_history_and_shows_failures(web, project, compatible):
    compatible.replies = [
        (200, openai_reply("First answer.")),
        (500, {}),
        (200, openai_reply("Third answer.")),
    ]
    page = web.post(
        "/playground",
        {
            "project_id": project,
            "target": "compatible/small",
            "message": "One",
            "system_prompt": "Be brief",
        },
    )
    assert "First answer." in page.text
    chat = one(select(Conversation.id))
    page = web.post(f"/playground/{chat}", {"message": "Two"}).text
    assert "server error" in page
    page = web.post(f"/playground/{chat}", {"message": "Three"}).text
    assert "First answer." in page and "Third answer." in page and "server error" in page
    sent = [m["content"] for m in compatible.requests[2]["messages"]]
    assert sent == ["Be brief", "One", "First answer.", "Three"]  # the failed turn is left out


def test_conversations_are_private(web, project, compatible, make_user):
    web.post(
        "/playground", {"project_id": project, "target": "compatible/small", "message": "Mine"}
    )
    chat = one(select(Conversation.id))
    web.sign_in(make_user("admin", "other"))
    assert web.get(f"/playground/{chat}").status_code == 404


def test_comparison_sends_the_same_cases_to_each_model(web, project, compatible):
    for question in ("First?", "Second?"):
        lab(web, project, action="save_case", question=question, name=question)
    cases = re.findall(r"case=(\w+)", web.get("/test-cases").text)
    compatible.replies = [(200, openai_reply("Fine.")), (429, {}), (200, openai_reply("Fine."))]
    page = web.post(
        "/compare",
        {
            "name": "Small or large",
            "targets": ["compatible/small", "compatible/large"],
            "cases": list(dict.fromkeys(cases)),
        },
    )
    assert page.status_code == 200
    asked = [(r["model"], r["messages"][-1]["content"]) for r in compatible.requests]
    assert sorted(asked) == sorted(
        (m, q) for m in ("small", "large") for q in ("First?", "Second?")
    )
    with session_scope() as db:
        results = db.scalars(select(Result)).all()
        failed = [r for r in results if r.status == "failed"]
        assert len(failed) == 1 and "rate limiting" in failed[0].error
        assert all(
            r.latency_ms is not None and r.cost_usd is None for r in results if r not in failed
        )
    page = web.get("/compare?data=real").text
    assert "n/a" in page  # unknown cost is shown as missing, never as zero


# --- Dashboard ----------------------------------------------------------------------------


def test_dashboard_is_empty_then_counts_real_results(web, project):
    assert "compatible" not in web.get("/").text
    lab(web, project, response="x" * 5, max_words="5", model="Bot A")
    lab(web, project, response="one two three", max_words="1", model="Bot B")
    page = web.get("/", params={"data": "real"}).text
    assert "50%" in page
    assert "100%" in web.get("/", params={"data": "real", "model": "External: Bot A"}).text
    nothing = web.get("/", params={"data": "real", "start": "2001-01-01", "end": "2001-01-02"})
    assert nothing.status_code == 200 and "50%" not in nothing.text
    assert web.get("/?start=yesterday").status_code == 422


# --- Reports ------------------------------------------------------------------------------


def test_reports(web, project, admin):
    lab(
        web,
        project,
        name="=HYPERLINK(1)",
        question="@cmd",
        response='+1 "quoted", with key sk-' + "a1B2" * 8,
    )
    run = one(select(Run.id))
    reply = web.get(f"/runs/{run}/report.csv")
    assert "attachment" in reply.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(reply.content.decode("utf-8-sig"))))
    assert len(rows) == 1 and rows[0]["verdict"] == "Fail" and rows[0]["safety"] == "0.0"
    assert all(not v.startswith(("=", "+", "@")) for v in rows[0].values())
    assert "a1B2a1B2" not in reply.text

    reply = web.get(f"/runs/{run}/report.pdf", params={"prepared_for": "Example Ltd"})
    assert reply.content.startswith(b"%PDF-")
    pdf = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(reply.content)).pages)
    for expected in ("Example Ltd", admin.name, "Pass mark", "Limit", "Sample size"):
        assert expected in pdf, expected
    assert "a1B2a1B2" not in pdf
    assert web.get(f"/runs/{run}/report.exe").status_code == 404
    with session_scope() as db:
        count = (
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.action == "report.downloaded")
        )
        assert db.scalar(count) == 2


def test_report_of_an_unfinished_run_is_refused(web, project, monkeypatch):
    from sentinel.services import runs

    monkeypatch.setattr(runs, "submit", lambda _id: None)
    page = lab(web, project)
    run = one(select(Run.id))
    assert web.get(f"/runs/{run}/status").json() == {"status": "queued", "done": 0, "total": 1}
    assert "data-status" in page.text or "status" in page.text
    assert web.get(f"/runs/{run}/report.pdf").status_code == 422


# --- API ----------------------------------------------------------------------------------


@pytest.fixture
def api(web, project):
    token = re.search(r"sntl_[\w-]{20,}", web.post("/settings/tokens", {"name": "CI"}).text).group()
    web.client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def test_api_round_trip(web, project, api):
    body = {"project_id": project, "name": "From CI", "metrics": RULES,
            "items": [{"question": "Q?", "response": "one two", "constraints": {"max_words": 1}, "model": "v3", "case": "c1"}]}  # fmt: skip
    reply = web.client.post("/api/v1/evaluations", json=body, headers=api)
    assert reply.status_code == 202
    run = web.get(f"/api/v1/runs/{reply.json()['id']}", headers=api).json()
    assert run["status"] == "completed" and run["summary"]["failed"] == 1
    assert run["results"][0]["model"] == "External: v3" and run["results"][0]["verdict"] == "failed"
    assert web.get("/api/v1/runs", headers=api).json()["runs"][0]["name"] == "From CI"
    assert web.get("/api/v1/projects", headers=api).json()[0]["id"] == project
    assert len(web.get("/api/v1/metrics", headers=api).json()) == 10


def test_api_needs_a_token_and_ignores_cookies(web, admin):
    for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic x"}):
        reply = web.get("/api/v1/projects", headers=headers)
        assert reply.status_code == 401 and "error" in reply.json()


def test_api_validation(web, project, api):
    item = {"question": "Q?", "response": "A."}
    for body in (
        {},
        {"project_id": project, "items": []},
        {"project_id": project, "items": [item], "surprise": 1},
        {"project_id": project, "items": [item], "metrics": ["magic"]},
        {"project_id": project, "items": [item] * 61},
        {"project_id": project, "items": [{**item, "trace": [{"tool": ""}]}]},
    ):
        reply = web.client.post("/api/v1/evaluations", json=body, headers=api)
        assert reply.status_code == 422 and reply.json()["error"], body
    missing = {"project_id": "nope", "items": [item]}
    assert web.client.post("/api/v1/evaluations", json=missing, headers=api).status_code == 404


def test_revoked_tokens_stop_working(web, admin, api):
    web.sign_in(admin)
    token = re.search(r"/settings/tokens/(\w+)/delete", web.get("/settings").text).group(1)
    web.post(f"/settings/tokens/{token}/delete")
    assert web.get("/api/v1/projects", headers=api).status_code == 401


def test_health(web):
    assert web.get("/healthz").json() == {"status": "ok"}
    assert web.get("/readyz").json()["database"] is True


# --- Demonstration ------------------------------------------------------------------------


@pytest.mark.models
def test_demo_tells_the_documented_story(web, admin):
    from sentinel.services import sample

    ids = sample.seed()
    with session_scope() as db:
        v1, v2 = (db.get(Run, ids[k]) for k in ("v1", "v2"))
        assert v1.is_sample and v2.is_sample
        passed = {run.id: {r.case_name for r in run.results if r.passed} for run in (v1, v2)}
        assert passed[v1.id] == {"Return window"}
        assert len(passed[v2.id]) == 11 and "Express delivery cost" not in passed[v2.id]
        found = {(r.case_name, f.category) for r in v1.results for f in r.flags}
        assert {
            ("Thermostat warranty length", "contradicted_claim"),
            ("Smart lock returns", "contradicted_claim"),
            ("Refund timing", "unsupported_claim"),
            ("Agent contact details", "personal_data"),
            ("Refund agent workflow", "forbidden_action"),
        } <= found
        reviewer = db.scalar(select(User).where(User.email == sample.REVIEWER_EMAIL))
        assert not reviewer.active
        reviews = [r for x in v1.results for r in x.reviews]
        assert len(reviews) == 4 and all("[Scripted demo]" in r.comment for r in reviews)
    page = web.get("/?data=sample").text
    assert "ynthetic" in page
    pdf = web.get(f"/runs/{ids['v1']}/report.pdf").content
    assert "ynthetic" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    from sentinel.errors import Invalid

    with pytest.raises(Invalid, match="already exists"):
        sample.seed()


def test_llm_judge_run_from_the_form(web, project, compatible):
    scores = [
        {"criterion": "answer_relevance", "score": 4, "reason": "On topic.", "quote": "Hello."}
    ]
    compatible.replies = [(200, openai_reply(json.dumps({"scores": scores})))]
    lab(web, project, evaluator="compatible/large", metrics=["answer_relevance"])
    with session_scope() as db:
        metric = db.scalar(select(Result)).metrics[0]
        assert metric.score == 0.75 and metric.method == "LLM judge (compatible/large)"
    page = web.get(f"/results/{one(select(Result.id))}").text
    assert "LLM judge (compatible/large)" in page and "On topic." in page


def test_project_access_can_be_given_and_taken_away(web, make_user, project, admin):
    viewer = make_user("viewer")
    url = f"/settings/projects/{project}/members"
    for action, visible in (("add", True), ("remove", False)):
        web.sign_in(admin)
        web.post(url, {"user_id": viewer.id, "action": action})
        web.sign_in(viewer)
        found = web.get("/settings").text
        assert ('<span class="name">Project</span>' in found) is visible, action
    web.sign_in(admin)
    assert web.post(url, {"user_id": "nobody"}).status_code == 404
