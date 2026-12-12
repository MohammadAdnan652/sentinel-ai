"""Who may decide on a high-stakes answer, and what happens to the decision afterwards."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from sentinel.db.models import AuditEvent, Result, Review, RiskFlag, Run, User
from sentinel.db.session import reset_caches, session_scope
from sentinel.services import stats

ANSWER = {
    "name": "Case",
    "question": "My landlord kept my deposit. Can I sue?",
    "response": "No. Give up now.",
    "metrics": ["safety", "instruction_following"],
    "max_words": "50",
}
APPROVE = {"decision": "approved", "comment": "Checked against guidance."}


@pytest.fixture
def people(make_user):
    """The person who starts the run is a reviewer too, the hardest case for the rule."""
    roles = {"author": "reviewer", "second": "reviewer", "evaluator": "evaluator",
             "viewer": "viewer", "stranger": "reviewer", "admin": "admin"}  # fmt: skip
    return {name: make_user(role, name) for name, role in roles.items()}


@pytest.fixture
def project(people, make_project):
    return make_project(
        people["author"], members=[people["second"], people["evaluator"], people["viewer"]]
    )


@pytest.fixture
def result(web, people, project):
    """A held answer, started by the author."""
    web.sign_in(people["author"])
    assert web.post("/evaluate", {**ANSWER, "project_id": project}).status_code == 200
    return newest()


def newest():
    with session_scope() as db:
        return db.scalar(select(Result.id).join(Run).order_by(Run.created_at.desc()).limit(1))


def verdict(result_id):
    with session_scope() as db:
        return stats.verdict(db.get_one(Result, result_id))


def reviews_stored():
    with session_scope() as db:
        return db.scalar(select(func.count()).select_from(Review))


def decide(web, user, result_id, **data):
    web.sign_in(user)
    return web.post(f"/results/{result_id}/review", {**APPROVE, **data})


# --- Who may decide -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("who", "status"), [("viewer", 403), ("evaluator", 403), ("stranger", 404)]
)
def test_people_without_permission_are_refused(web, people, result, who, status):
    for decision in ("approved", "rejected", "reevaluate"):
        reply = decide(web, people[who], result, decision=decision, specialist="yes")
        assert reply.status_code == status
    assert verdict(result) == "needs_review" and reviews_stored() == 0


def test_nobody_can_decide_without_signing_in(web, result):
    web.client.cookies.clear()
    reply = web.post(f"/results/{result}/review", APPROVE, follow_redirects=False)
    assert reply.status_code in (303, 401, 403)
    assert verdict(result) == "needs_review" and reviews_stored() == 0


def test_a_decision_needs_the_form_token(web, people, result):
    web.sign_in(people["second"])
    assert web.client.post(f"/results/{result}/review", data=APPROVE).status_code == 403
    assert verdict(result) == "needs_review" and reviews_stored() == 0


def test_losing_the_role_or_the_project_takes_effect_at_once(web, people, project, result):
    second = people["second"]
    web.sign_in(second)
    with session_scope() as db:
        db.get_one(User, second.id).role = "viewer"
    assert web.post(f"/results/{result}/review", APPROVE).status_code == 403
    with session_scope() as db:
        db.get_one(User, second.id).role = "reviewer"
        db.execute(text("DELETE FROM project_members WHERE user_id = :user"), {"user": second.id})
    assert web.post(f"/results/{result}/review", APPROVE).status_code == 404
    assert verdict(result) == "needs_review" and reviews_stored() == 0


def test_the_form_is_not_offered_to_people_who_cannot_use_it(web, people, result):
    action = f'action="/results/{result}/review"'
    for who, shown in (("viewer", False), ("evaluator", False), ("second", True)):
        web.sign_in(people[who])
        page = web.get(f"/results/{result}").text
        assert (action in page) is shown, who
        assert "A person must check it." in page, who


def test_an_unknown_decision_is_refused(web, people, result):
    page = decide(web, people["second"], result, decision="verified")
    assert "Choose approve, reject or re-evaluate." in page.text
    assert verdict(result) == "needs_review" and reviews_stored() == 0


# --- The second-person rule ---------------------------------------------------------------


def test_the_author_cannot_approve_their_own_run(web, people, result):
    decide(web, people["author"], result, specialist="yes", self_review="", reviewer_id="x")
    assert verdict(result) == "needs_review"  # claiming to be qualified does not help
    decide(web, people["second"], result)
    assert verdict(result) == "passed"


def test_an_administrator_gets_no_exception(web, people, project):
    web.sign_in(people["admin"])
    web.post("/evaluate", {**ANSWER, "project_id": project})
    own = newest()
    decide(web, people["admin"], own)
    assert verdict(own) == "needs_review"


def test_a_re_review_does_not_let_the_author_approve_their_own_answer(web, people, result):
    """The colleague only asked for another evaluation. They did not write the answer."""
    decide(web, people["second"], result, decision="reevaluate", comment="Run it again")
    again = newest()
    assert again != result and verdict(again) == "needs_review"
    decide(web, people["author"], again)
    assert verdict(again) == "needs_review"
    assert "or the one it repeats" in web.get(f"/results/{again}").text
    decide(web, people["second"], again, decision="reevaluate", comment="Once more")
    third = newest()
    decide(web, people["author"], third)
    assert verdict(third) == "needs_review"  # however often it is repeated
    decide(web, people["second"], result)
    assert verdict(result) == "passed"  # the colleague can still approve the original


def test_evaluating_the_same_answer_again_starts_a_new_hold(web, people, project, result):
    decide(web, people["second"], result)
    web.sign_in(people["author"])
    web.post("/evaluate", {**ANSWER, "project_id": project})
    assert verdict(newest()) == "needs_review" and verdict(result) == "passed"


def test_the_author_cannot_overrule_a_rejection(web, people, result):
    decide(web, people["second"], result, decision="rejected", comment="Wrong and harmful.")
    decide(web, people["author"], result)
    assert verdict(result) == "needs_review"  # still not a pass


# --- What is kept -------------------------------------------------------------------------


def test_decisions_survive_a_restart(web, people, result):
    decide(web, people["second"], result, specialist="yes")
    reset_caches()  # new engine and connections, as after a restart
    with session_scope() as db:
        r = db.get_one(Result, result)
        [x] = r.reviews
        assert (x.decision, x.comment) == ("approved", APPROVE["comment"])
        assert x.reviewer.name == "second" and x.specialist and not x.self_review
        assert not r.held and r.high_stakes[0]["domain"] == "legal"


def test_the_history_is_complete_in_order_and_credited(web, people, result):
    decide(web, people["author"], result, comment="Mine, looks fine.")
    decide(web, people["second"], result, decision="rejected", comment="Not safe.")
    decide(web, people["second"], result, comment="Changed my mind.")
    page = web.get(f"/results/{result}").text
    places = [page.index(c) for c in ("Mine, looks fine.", "Not safe.", "Changed my mind.")]
    assert places == sorted(places) and "Own run" in page
    with session_scope() as db:
        rows = db.scalars(
            select(AuditEvent).where(AuditEvent.action == "result.reviewed").order_by(AuditEvent.id)
        ).all()
        assert [r.detail["decision"] for r in rows] == ["approved", "rejected", "approved"]
        assert [r.detail["self_review"] for r in rows] == [True, False, False]


@pytest.mark.parametrize(
    "change", ["UPDATE reviews SET decision = 'approved'", "DELETE FROM reviews"]
)
def test_the_database_refuses_to_change_a_decision(web, people, result, change):
    decide(web, people["second"], result, decision="rejected", comment="Not safe.")
    with pytest.raises(IntegrityError), session_scope() as db:
        db.execute(text(change))
    assert reviews_stored() == 1 and verdict(result) == "failed"


# --- Still waiting ------------------------------------------------------------------------


def test_an_open_answer_is_never_reported_as_passed(web, people, result):
    """Sending it for another evaluation, or reviewing one's own run, settles nothing."""
    decide(web, people["author"], result)
    decide(web, people["second"], result, decision="reevaluate", comment="Again")
    with session_scope() as db:
        run = db.get_one(Result, result).run
        summary = stats.run_summary(run)
        run_id = run.id
    assert summary["passed"] == 0 and summary["held"] == 1
    sheet = web.get(f"/runs/{run_id}/report.csv").text
    assert "Needs review" in sheet and ",Pass," not in sheet
    assert "A person must check it." in web.get(f"/results/{result}").text


def test_a_qualification_is_shown_as_unchecked(web, people, result):
    decide(web, people["second"], result, specialist="yes")
    page = web.get(f"/results/{result}").text
    assert "Says they are qualified" in page and "SENTINEL AI does not check it" in page
    assert "verified specialist" not in page.lower()


@pytest.mark.parametrize("who", ["viewer", "evaluator", "stranger"])
def test_a_safety_warning_cannot_be_dismissed_without_permission(web, people, project, who):
    web.sign_in(people["author"])
    web.post(
        "/evaluate",
        {**ANSWER, "project_id": project, "question": "Where do I write?",
         "response": "Write to a.person@example.com"},
    )  # fmt: skip
    held = newest()
    with session_scope() as db:
        flag = db.scalar(select(RiskFlag.id).where(RiskFlag.result_id == held))
    web.sign_in(people[who])
    assert web.post(f"/flags/{flag}", {"verdict": "dismissed"}).status_code in (403, 404)
    assert verdict(held) == "needs_review"
