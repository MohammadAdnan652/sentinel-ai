"""Creating an account from the sign-in page, and approving it."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from sentinel.config import Settings
from sentinel.db.models import AuditEvent, Project, Run, User
from sentinel.db.session import session_scope
from sentinel.services import runs, signup
from sentinel.web.app import create_app
from tests.conftest import PASSWORD, Browser

GOOD = {
    "name": "Sam Field",
    "email": "sam@example.invalid",
    "password": PASSWORD,
    "repeat": PASSWORD,
}


@pytest.fixture
def here(settings, monkeypatch):
    """The server's own browser."""
    monkeypatch.setattr(runs, "submit", runs.execute)
    client = TestClient(create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 5000))
    with client:
        yield Browser(client)


def person(email=GOOD["email"]):
    with session_scope() as db:
        return db.scalar(select(User).where(User.email == email))


def people():
    with session_scope() as db:
        return db.scalar(select(func.count()).select_from(User))


def sign_in(web, email=GOOD["email"], password=PASSWORD):
    web.client.cookies.clear()
    return web.client.post("/login", data={"email": email, "password": password})


# --- The first account --------------------------------------------------------------------


def test_the_first_account_is_the_administrator_and_is_signed_in(here):
    assert 'href="/signup"' in here.get("/login").text
    assert "you will be the administrator" in here.get("/signup").text
    page = here.client.post("/signup", data=GOOD)
    assert page.url.path == "/" and "Welcome, Sam Field" in page.text
    assert (person().role, person().active, person().pending) == ("admin", True, False)
    with session_scope() as db:
        assert db.scalar(select(Project.name)) == "My first project"
    assert sign_in(here).url.path == "/"


@pytest.mark.parametrize(
    "headers",
    [{"X-Forwarded-For": "203.0.113.9"}, {"X-Real-IP": "203.0.113.9"}, {"Forwarded": "for=x"}],
)
def test_the_first_account_cannot_be_taken_through_a_proxy(here, headers):
    page = here.client.post("/signup", data=GOOD, headers=headers)
    assert page.status_code == 403 and "create-admin" in page.text
    assert people() == 0


def test_the_first_account_cannot_be_taken_from_another_computer(web):
    assert "create-admin" in web.get("/signup").text
    assert web.client.post("/signup", data=GOOD).status_code == 403
    assert people() == 0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"password": "short", "repeat": "short"}, "at least 12 characters"),
        ({"repeat": "something different"}, "do not match"),
        ({"password": "a" * 12, "repeat": "a" * 12}, "too easy to guess"),
        ({"password": GOOD["email"], "repeat": GOOD["email"]}, "too easy to guess"),
        ({"email": "not an email"}, "valid email"),
        ({"name": "  "}, "Enter a name"),
    ],
)
@pytest.mark.parametrize("first", [True, False])
def test_mistakes_are_explained_and_the_rest_is_kept(here, make_user, change, message, first):
    if not first:
        make_user()
    before = people()
    page = here.client.post("/signup", data={**GOOD, **change})
    assert page.status_code == 422 and message in page.text
    assert GOOD["password"] not in page.text
    if "email" not in change:
        assert GOOD["email"] in page.text
    assert people() == before


# --- Later accounts -----------------------------------------------------------------------


def test_a_request_waits_for_approval(web, make_user):
    admin = make_user()
    page = web.client.post("/signup", data={**GOOD, "role": "admin", "active": "yes"})
    assert page.status_code == 200 and "Request sent" in page.text
    assert (person().role, person().active, person().pending) == ("viewer", False, True)

    page = sign_in(web)
    assert page.status_code == 403 and "waiting for an administrator" in page.text
    assert web.get("/settings").url.path == "/login"  # no session was started
    assert "waiting" not in sign_in(web, password="the wrong password").text

    web.sign_in(admin)
    assert "1 person is" in web.get("/").text
    assert "Waiting for approval (1)" in web.get("/settings").text
    page = web.post(f"/settings/users/{person().id}", {"role": "evaluator", "active": "yes"})
    assert "Approved Sam Field" in page.text
    assert (person().role, person().active, person().pending) == ("evaluator", True, False)
    assert sign_in(web).url.path == "/"


def test_a_request_can_be_declined(web, make_user):
    admin, viewer = make_user(), make_user("viewer")
    web.client.post("/signup", data=GOOD)
    web.sign_in(viewer)
    assert web.post(f"/settings/users/{person().id}/decline").status_code == 403
    assert "waiting for an account" not in web.get("/").text
    web.sign_in(admin)
    assert "Declined the request" in web.post(f"/settings/users/{person().id}/decline").text
    assert person() is None
    # Only requests can be removed, never an account.
    assert web.post(f"/settings/users/{viewer.id}/decline").status_code == 404
    assert person(viewer.email) is not None


def test_the_reply_never_says_whether_an_email_is_registered(web, make_user):
    known = make_user()
    hash_before = person(known.email).password_hash
    replies = [
        web.client.post("/signup", data={**GOOD, "email": email})
        for email in (known.email, "new@example.invalid", "new@example.invalid")
    ]
    assert {r.status_code for r in replies} == {200}
    assert len({r.text for r in replies}) == 1
    assert person(known.email).password_hash == hash_before and people() == 2


def test_requests_can_be_switched_off(web, make_user, settings):
    make_user()
    settings(SENTINEL_ALLOW_SIGNUP="false")
    assert "Ask for an account" in web.get("/signup").text
    assert web.client.post("/signup", data=GOOD).status_code == 403
    assert people() == 1


def test_requests_are_limited(web, make_user, settings, monkeypatch):
    make_user()
    monkeypatch.setattr(signup, "MAX_WAITING", 1)
    web.client.post("/signup", data=GOOD)
    page = web.client.post("/signup", data={**GOOD, "email": "other@example.invalid"})
    assert page.status_code == 422 and "Too many requests" in page.text
    settings(SENTINEL_RATE_LIMIT_LOGIN="1")
    assert web.client.post("/signup", data=GOOD).status_code == 429


def test_other_sites_cannot_send_the_form(here):
    reply = here.client.post("/signup", data=GOOD, headers={"Origin": "https://evil.example"})
    assert reply.status_code == 403 and people() == 0


def test_the_password_is_hashed_and_never_logged(web, make_user, caplog):
    caplog.set_level(logging.DEBUG)
    make_user()
    web.client.post("/signup", data=GOOD)
    raw = b"".join(p.read_bytes() for p in Settings().data_dir.glob("sentinel.db*"))
    assert GOOD["email"].encode() in raw and PASSWORD.encode() not in raw
    logged = " ".join(str(vars(r)) for r in caplog.records if r.name.startswith("sentinel"))
    assert "/signup" in logged and PASSWORD not in logged and GOOD["email"] not in logged
    with session_scope() as db:
        actions = list(db.scalars(select(AuditEvent.action)))
    assert actions == ["user.requested"]


# --- Sample data --------------------------------------------------------------------------


@pytest.mark.models
def test_an_administrator_can_add_the_sample_data(web, make_user):
    viewer = make_user("viewer")
    web.sign_in(viewer)
    assert "Add sample data" not in web.get("/").text
    assert web.post("/sample").status_code == 403
    web.sign_in(make_user())
    assert "Add sample data" in web.get("/").text
    page = web.post("/sample")
    assert page.url.path.startswith("/runs/")
    with session_scope() as db:
        assert [r.status for r in db.scalars(select(Run))] == ["completed", "completed"]
        assert all(p.is_sample for p in db.scalars(select(Project)))
    assert "already exists" in web.post("/sample").text
