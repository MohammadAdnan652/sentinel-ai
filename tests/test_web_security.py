"""Sign-in, sessions, CSRF, roles, isolation, rate limits, headers and injection."""

import logging
import re

import pytest
from sqlalchemy import select, text

from sentinel.db.models import ApiToken, AuditEvent, Session, User
from sentinel.db.session import session_scope
from tests.conftest import PASSWORD

PAGES = ["/", "/runs", "/evaluate", "/test-cases", "/compare", "/knowledge", "/brain", "/playground",
         "/risk", "/review", "/audit", "/methodology", "/settings"]  # fmt: skip


def no_redirect(web, url):
    return web.get(url, follow_redirects=False)


def test_every_page_needs_a_sign_in(web):
    for url in PAGES:
        reply = no_redirect(web, url)
        assert (reply.status_code, reply.headers["location"]) == (303, "/login"), url


def test_every_page_opens_for_every_role(web, make_user):
    for role in ("viewer", "evaluator", "reviewer", "admin"):
        web.sign_in(make_user(role))
        for url in PAGES:
            expected = 403 if url == "/audit" and role != "admin" else 200
            assert web.get(url).status_code == expected, (role, url)


def test_sign_in_and_out(web, make_user):
    user = make_user()
    assert web.sign_in(user, "wrong password!").status_code == 401
    assert no_redirect(web, "/").status_code == 303
    web.sign_in(user)
    cookie = web.client.cookies["sentinel_session"]
    assert web.get("/").status_code == 200
    web.post("/logout")
    web.client.cookies.set("sentinel_session", cookie)  # a stolen copy stops working too
    assert no_redirect(web, "/").status_code == 303


def test_unknown_and_wrong_password_look_the_same(web, make_user):
    make_user()
    pages = [
        web.client.post("/login", data={"email": mail, "password": "x" * 12})
        for mail in ("admin@example.invalid", "nobody@example.invalid")
    ]
    assert [p.status_code for p in pages] == [401, 401]
    errors = [re.search(r"That email and password[^<]+", p.text).group() for p in pages]
    assert errors[0] == errors[1]


def test_session_cookie_flags(web, make_user, settings):
    cookie = web.client.post(
        "/login", data={"email": make_user().email, "password": PASSWORD}, follow_redirects=False
    ).headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    settings(SENTINEL_SECURE_COOKIES="true")
    cookie = web.client.post(
        "/login",
        data={"email": "admin@example.invalid", "password": PASSWORD},
        follow_redirects=False,
    ).headers["set-cookie"]
    assert "Secure" in cookie


def test_secrets_are_stored_hashed(web, make_user):
    web.sign_in(make_user())
    page = web.post("/settings/tokens", {"name": "CI"}).text
    token = re.search(r"sntl_[\w-]{20,}", page).group()
    assert token not in web.get("/settings").text
    with session_scope() as db:
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$")
        assert (
            web.client.cookies["sentinel_session"]
            not in db.scalars(select(Session.token_hash)).all()
        )
        assert token not in str(db.scalar(select(ApiToken.token_hash)))


def test_expired_sessions_stop_working(web, make_user):
    web.sign_in(make_user())
    with session_scope() as db:
        db.execute(text("UPDATE sessions SET expires_at = '2020-01-01 00:00:00.000000'"))
    assert no_redirect(web, "/").status_code == 303


def test_deactivated_users_are_signed_out(web, make_user):
    admin, other = make_user("admin"), make_user("viewer")
    web.sign_in(other)
    cookie = web.client.cookies["sentinel_session"]
    web.sign_in(admin)
    web.post(f"/settings/users/{other.id}", {"role": "viewer", "active": "no"})
    web.client.cookies.clear()
    web.client.cookies.set("sentinel_session", cookie)
    assert no_redirect(web, "/").status_code == 303
    assert web.sign_in(other).status_code == 401


def test_password_change_ends_all_sessions(web, make_user):
    user = make_user()
    web.sign_in(user)
    web.post("/settings/password", {"current": "wrong wrong wrong", "password": "new password 123"})
    assert no_redirect(web, "/").status_code == 200
    web.post("/settings/password", {"current": PASSWORD, "password": "new password 123"})
    assert no_redirect(web, "/").status_code == 303
    web.sign_in(user, "new password 123")
    assert no_redirect(web, "/").status_code == 200


def form_routes():
    from sentinel.web.pages import router

    # These are used before anyone is signed in, so there is no session to hold a token. The
    # check on the Origin header protects them (see test_password_reset.py and
    # test_signup.py).
    signed_out = {"/login", "/signup", "/forgot-password", "/reset-password"}
    return [r.path for r in router.routes if "POST" in r.methods and r.path not in signed_out]


def test_every_form_rejects_a_missing_csrf_token(web, make_user):
    web.sign_in(make_user())
    routes = form_routes()
    assert len(routes) >= 15
    for path in routes:
        url = re.sub(r"\{\w+\}", "x", path)
        assert web.client.post(url, data={}).status_code == 403, path
        assert web.client.post(url, data={"csrf": "wrong"}).status_code == 403, path


def test_cross_site_posts_are_blocked(web, make_user):
    web.sign_in(make_user())
    reply = web.post("/logout", headers={"Origin": "https://evil.example"})
    assert reply.status_code == 403
    assert web.post("/logout", headers={"Origin": "http://testserver"}).status_code == 200


def test_roles(web, make_user, make_project):
    viewer = make_user("viewer")
    project = make_project(make_user("admin"), members=[viewer])
    web.sign_in(viewer)
    lab = web.post(
        "/evaluate",
        {"project_id": project, "question": "Q?", "response": "A.", "metrics": ["safety"]},
    )
    assert lab.status_code == 422 and "evaluator role" in lab.text
    for url, data in [
        ("/settings/users", {}),
        (f"/settings/users/{viewer.id}", {"role": "admin", "active": "yes"}),
        (f"/settings/projects/{project}/members", {"user_id": viewer.id}),
    ]:
        assert web.post(url, data).status_code == 403, url
    with session_scope() as db:
        assert db.get(User, viewer.id).role == "viewer"


def test_people_cannot_see_other_projects(web, make_user, make_project):
    owner, stranger = make_user("admin"), make_user("reviewer", "stranger")
    project = make_project(owner, "Private plans")
    web.sign_in(owner)
    web.post(
        "/evaluate",
        {
            "project_id": project,
            "name": "Hidden run",
            "question": "Q?",
            "response": "A.",
            "metrics": ["safety"],
        },
    )
    with session_scope() as db:
        run, result = db.execute(
            text("SELECT runs.id, results.id FROM runs JOIN results ON run_id = runs.id")
        ).one()
    web.sign_in(stranger)
    for url in (
        f"/runs/{run}",
        f"/results/{result}",
        f"/runs/{run}/status",
        f"/runs/{run}/report.pdf",
        f"/evaluate?result={result}",
    ):
        assert web.get(url).status_code == 404, url
    assert web.post(f"/results/{result}/review", {"decision": "approved"}).status_code == 404
    for url in PAGES:
        page = web.get(url).text
        assert "Private plans" not in page and "Hidden run" not in page, url


def test_login_rate_limit(web, make_user, settings):
    settings(SENTINEL_RATE_LIMIT_LOGIN="3")
    data = {"email": "a@example.invalid", "password": "x"}
    codes = [web.client.post("/login", data=data).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]


def test_security_headers_and_host_check(web):
    reply = web.get("/login")
    assert "script-src 'self'" in reply.headers["content-security-policy"]
    assert "unsafe-inline" not in reply.headers["content-security-policy"]
    assert reply.headers["x-content-type-options"] == "nosniff"
    assert reply.headers["cache-control"] == "no-store"
    assert web.get("/login", headers={"Host": "evil.example"}).status_code == 400


def test_pages_have_no_inline_script_or_style(web, make_user):
    web.sign_in(make_user())
    for url in PAGES:
        page = web.get(url).text
        assert not re.search(r"<script(?![^>]*\bsrc=)|\sstyle=|\son\w+=|javascript:", page), url


def test_too_large_requests_are_refused(web, make_user, settings):
    web.sign_in(make_user())
    assert web.client.post("/login", content=b"a" * 12_000_000).status_code == 413


@pytest.mark.parametrize(
    "attack", ["' OR 1=1 --", "x'); DROP TABLE users;--", "%", "../../etc/passwd"]
)
def test_sql_injection_attempts_find_nothing(web, make_user, attack):
    web.sign_in(make_user())
    for url, key in [
        ("/", "project"),
        ("/", "model"),
        ("/risk", "category"),
        ("/audit", "action"),
        ("/runs", "project"),
    ]:
        assert web.get(url, params={key: attack}).status_code == 200
    assert web.get(f"/runs/{attack}").status_code == 404
    assert web.sign_in(type("U", (), {"email": attack})).status_code == 401
    with session_scope() as db:
        assert db.scalar(select(User)) is not None


def test_user_text_is_escaped(web, make_user, make_project):
    web.sign_in(make_user())
    bad = "<script>alert(1)</script>"
    project = make_project(make_user("admin", "second"), bad)
    page = web.post(
        "/evaluate",
        {
            "project_id": project,
            "name": bad,
            "question": bad,
            "response": bad,
            "metrics": ["safety"],
        },
    )
    assert page.status_code == 200 and "&lt;script&gt;" in page.text
    for url in PAGES:
        assert bad not in web.get(url).text, url


def test_static_files_cannot_be_escaped(web):
    for path in ("/static/../app.py", "/static/%2e%2e/app.py", "/static/..%5capp.py"):
        assert web.get(path).status_code == 404


def test_logs_hold_no_content_or_credentials(web, make_user, make_project, caplog):
    caplog.set_level(logging.DEBUG)
    user = make_user()
    web.sign_in(user)
    web.post(
        "/evaluate",
        {
            "project_id": make_project(user),
            "question": "private question",
            "response": "private answer",
            "metrics": ["safety"],
        },
    )
    web.get("/knowledge", params={"q": "private search"})
    seen = "\n".join(
        f"{r.getMessage()} {vars(r)}" for r in caplog.records if r.name.startswith("sentinel")
    )
    assert "/evaluate" in seen
    for secret in (
        "private",
        PASSWORD,
        web.csrf,
        web.client.cookies["sentinel_session"],
        user.email,
    ):
        assert secret not in seen


def test_audit_trail(web, make_user):
    web.sign_in(make_user(), "wrong password!")
    web.sign_in(type("U", (), {"email": "admin@example.invalid"}))
    web.post("/settings/projects", {"name": "New"})
    with session_scope() as db:
        actions = db.scalars(select(AuditEvent.action).order_by(AuditEvent.id)).all()
    assert {"login.failed", "login.succeeded", "project.created"} <= set(actions)
    page = web.get("/audit?action=project.created").text
    assert "created a project" in page


def test_unexpected_errors_show_a_reference_not_details(web, make_user, monkeypatch):
    from sentinel.services import stats

    web.sign_in(make_user())
    monkeypatch.setattr(stats, "dashboard", lambda *_: 1 / 0)
    page = web.get("/")
    assert page.status_code == 500 and "Reference:" in page.text
    assert "division" not in page.text and "Traceback" not in page.text
