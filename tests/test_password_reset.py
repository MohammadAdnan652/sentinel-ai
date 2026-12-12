"""The forgotten-password workflow, against a real SMTP conversation on this computer."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select, update

from sentinel import mail
from sentinel.config import Settings
from sentinel.db.models import AuditEvent, PasswordReset, Session, User, utcnow
from sentinel.db.session import session_scope
from sentinel.errors import Invalid
from sentinel.services import password_reset
from tests.conftest import PASSWORD, SITE, link_token

NEW = "seven green kettles"


def ask(web, email):
    return web.client.post("/forgot-password", data={"email": email})


def usable(web, token):
    return web.client.get(f"/reset-password?token={token}").status_code == 200


def change(web, token, password=NEW, repeat=None, **kwargs):
    data = {"token": token, "password": password, "repeat": password if repeat is None else repeat}
    return web.client.post("/reset-password", data=data, **kwargs)


def sign_in_status(web, user, password):
    web.client.cookies.clear()
    data = {"email": user.email, "password": password}
    return web.client.post("/login", data=data, follow_redirects=False).status_code


def test_the_whole_workflow(web, make_user, mailbox):
    user = make_user("viewer")
    web.sign_in(user)
    assert 'href="/forgot-password"' in web.client.get("/login").text

    page = ask(web, f"  {user.email.upper()} ")
    assert page.status_code == 200 and "Check your email" in page.text
    [message] = mailbox.messages
    assert message["To"] == user.email
    token = link_token(message)

    for _ in range(2):  # mail scanners open links, which must not use them up
        page = web.client.get(f"/reset-password?token={token}")
        assert page.status_code == 200 and token in page.text
        assert page.headers["cache-control"] == "no-store"
        assert page.headers["referrer-policy"] == "same-origin"

    done = change(web, token)
    assert done.url.path == "/login" and "Your password was changed" in done.text
    with session_scope() as db:
        assert db.scalars(select(Session)).all() == []  # signed out everywhere
    assert sign_in_status(web, user, PASSWORD) == 401
    assert sign_in_status(web, user, NEW) == 303
    assert mailbox.messages[1]["Subject"] == "Your SENTINEL AI password was changed"

    again = change(web, token, "another good password")
    assert again.status_code == 410 and "used already" in again.text
    assert web.client.get(f"/reset-password?token={token}").status_code == 410
    assert sign_in_status(web, user, NEW) == 303


def test_the_answer_never_says_whether_an_account_exists(web, make_user, mailbox):
    known, closed = make_user("viewer"), make_user("reviewer")
    with session_scope() as db:
        db.get(User, closed.id).active = False
    replies = [ask(web, mail) for mail in (known.email, closed.email, "nobody@example.invalid")]
    assert {r.status_code for r in replies} == {200}
    assert len({r.text for r in replies}) == 1
    assert [m["To"] for m in mailbox.messages] == [known.email]


def test_the_account_is_looked_up_only_after_the_reply(web, make_user, mailbox, monkeypatch):
    """Slow mail for real accounts would otherwise show which addresses exist."""
    order = []
    monkeypatch.setattr(password_reset, "deliver", lambda _email: order.append("lookup"))
    from sentinel.web import pages

    original = pages.render
    monkeypatch.setattr(
        pages, "render", lambda *a, **k: (order.append("page"), original(*a, **k))[1]
    )
    ask(web, make_user().email)
    assert order == ["page", "lookup"]


def test_only_a_hash_is_stored_and_nothing_secret_is_logged(web, make_user, mailbox, caplog):
    caplog.set_level(logging.DEBUG)
    user = make_user()
    ask(web, user.email)
    token = link_token(mailbox.messages[0])
    change(web, token)
    with session_scope() as db:
        [record] = db.scalars(select(PasswordReset))
        events = [(e.action, str(e.detail)) for e in db.scalars(select(AuditEvent))]
    assert record.token_hash != token and len(record.token_hash) == 64
    raw = b"".join(p.read_bytes() for p in Settings().data_dir.glob("sentinel.db*"))
    assert token.encode() not in raw and NEW.encode() not in raw
    logged = " ".join(str(vars(r)) for r in caplog.records if r.name.startswith("sentinel"))
    assert "/reset-password" in logged
    for secret in (token, NEW, user.email):
        assert secret not in logged
    assert ("user.reset_requested", "{}") in events and ("user.password_reset", "{}") in events


def test_links_expire(web, make_user, mailbox):
    ask(web, make_user().email)
    token = link_token(mailbox.messages[0])
    assert usable(web, token)
    with session_scope() as db:
        record = db.scalar(select(PasswordReset))
        assert timedelta(minutes=29) < record.expires_at - utcnow() <= timedelta(minutes=30)
        db.execute(update(PasswordReset).values(expires_at=utcnow() - timedelta(seconds=1)))
    assert web.client.get(f"/reset-password?token={token}").status_code == 410
    assert change(web, token).status_code == 410


@pytest.mark.parametrize("token", ["", "wrong", "x" * 5000])
def test_made_up_links_are_refused(web, mailbox, token):
    page = web.client.get("/reset-password", params={"token": token})
    assert page.status_code == 410 and 'name="password"' not in page.text
    assert change(web, token).status_code == 410


@pytest.mark.parametrize(
    ("password", "repeat", "message"),
    [
        ("short one", None, "at least 12 characters"),
        ("x" * 300, None, "too easy to guess"),
        ("abcdefghij" * 30, None, "at most 256 characters"),
        ("aaaaaaaaaaaaaa", None, "too easy to guess"),
        ("viewer@example.invalid", None, "too easy to guess"),
        (PASSWORD, None, "different from your current one"),
        (NEW, "something else entirely", "do not match"),
    ],
)
def test_bad_passwords_are_refused_and_the_link_still_works(
    web, make_user, mailbox, password, repeat, message
):
    user = make_user("viewer")
    ask(web, user.email)
    token = link_token(mailbox.messages[0])
    page = change(web, token, password, repeat)
    assert page.status_code == 422 and message in page.text
    assert password not in page.text
    assert sign_in_status(web, user, PASSWORD) == 303
    assert change(web, token).url.path == "/login"


def test_using_one_link_cancels_the_others(web, make_user, mailbox):
    user = make_user()
    ask(web, user.email)
    ask(web, user.email)
    first, second = map(link_token, mailbox.messages)
    assert usable(web, first) and usable(web, second)
    change(web, second)
    assert change(web, first, "another good password").status_code == 410


def test_changing_the_password_in_settings_cancels_links(web, make_user, mailbox):
    user = make_user()
    ask(web, user.email)
    assert usable(web, link_token(mailbox.messages[0]))
    web.sign_in(user)
    web.post("/settings/password", {"current": PASSWORD, "password": NEW})
    assert change(web, link_token(mailbox.messages[0]), "another good password").status_code == 410


def test_a_deactivated_account_cannot_use_its_link(web, make_user, mailbox):
    user = make_user()
    ask(web, user.email)
    assert usable(web, link_token(mailbox.messages[0]))
    with session_scope() as db:
        db.get(User, user.id).active = False
    assert change(web, link_token(mailbox.messages[0])).status_code == 410


def test_two_requests_at_once_use_a_link_once(make_user, mailbox):
    user = make_user()
    with session_scope() as db:
        _, token = password_reset.issue(db, user.email)

    def use(password):
        try:
            with session_scope() as db:
                password_reset.complete(db, token, password, password)
            return True
        except Exception:
            return False

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(use, [f"{NEW} {n}" for n in range(4)]))
    assert results.count(True) == 1


def test_one_account_gets_few_emails_and_one_address_few_tries(web, make_user, mailbox, settings):
    user = make_user()
    pages = {ask(web, user.email).text for _ in range(5)}
    assert len(mailbox.messages) == password_reset.MAX_PER_HOUR and len(pages) == 1
    settings(SENTINEL_RATE_LIMIT_LOGIN="5")
    assert ask(web, "nobody@example.invalid").status_code == 429


def test_links_ignore_the_host_header(web, make_user, mailbox):
    user = make_user()
    web.client.post(
        "/forgot-password", data={"email": user.email}, headers={"X-Forwarded-Host": "evil.invalid"}
    )
    text = mailbox.messages[0].get_payload(decode=True).decode()
    assert "evil" not in text and f"{SITE}/reset-password?token=" in text


def test_another_site_cannot_submit_the_forms(web, mailbox):
    for url in ("/forgot-password", "/reset-password"):
        reply = web.client.post(url, data={}, headers={"Origin": "https://evil.invalid"})
        assert reply.status_code == 403


def test_without_email_it_says_so_and_creates_nothing(web, make_user):
    user = make_user()
    assert "Forgot password?" in web.client.get("/login").text
    assert "Password reset is unavailable" in web.client.get("/forgot-password").text
    reply = ask(web, user.email)
    assert reply.status_code == 503 and "Password reset is unavailable" in reply.text
    assert "Check your email" not in reply.text
    with session_scope() as db:
        assert db.scalar(select(PasswordReset)) is None
    web.sign_in(user)
    page = web.get("/settings").text
    assert "SENTINEL_SMTP_HOST" in page and "SENTINEL_PUBLIC_URL" in page


def test_an_outage_is_reported_the_same_way_to_everyone(web, make_user, mailbox):
    mailbox.shutdown()
    mailbox.server_close()
    user = make_user()
    replies = [ask(web, address) for address in (user.email, "nobody@example.invalid")]
    assert [r.status_code for r in replies] == [503, 503]
    assert all("no reset link was sent" in r.text for r in replies)
    assert all("Check your email" not in r.text for r in replies)


def test_a_refused_message_is_logged_without_the_address(web, make_user, mailbox, caplog):
    mailbox.refuse = True
    user = make_user()
    assert ask(web, user.email).status_code == 200
    failures = [r for r in caplog.records if r.getMessage() == "reset_email_failed"]
    assert len(failures) == 1
    assert user.email not in str(vars(failures[0]))


def test_mail_is_never_sent_without_the_encryption_asked_for(web, make_user, mailbox, settings):
    """The test server offers no encryption, so asking for it must stop everything."""
    for mode in ("starttls", "tls"):
        settings(SENTINEL_SMTP_SECURITY=mode)
        assert ask(web, make_user(name=mode).email).status_code == 503
        with pytest.raises(mail.MailError):
            mail.send("a@example.invalid", "Subject", "Text")
    assert mailbox.messages == []


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b\r\nBcc: c@example.invalid"])
def test_an_address_must_look_like_one(web, mailbox, email):
    reply = ask(web, email)
    assert reply.status_code == 422 and "valid email" in reply.text
    assert mailbox.messages == []


def test_unsafe_mail_settings_are_refused():
    for values in (
        {"public_url": "http://sentinel.example.com"},
        {"public_url": "sentinel.example.com"},
        {"smtp_host": "mail.example.com", "smtp_security": "none"},
    ):
        with pytest.raises(ValidationError):
            Settings(**values)
    assert Settings(public_url="http://localhost:8000/").public_url == "http://localhost:8000"


def test_old_records_are_cleared(make_user, mailbox):
    user = make_user()
    with session_scope() as db:
        password_reset.issue(db, user.email)
        db.execute(update(PasswordReset).values(created_at=utcnow() - timedelta(days=2)))
    with session_scope() as db:
        password_reset.issue(db, user.email)
    with session_scope() as db:
        assert len(db.scalars(select(PasswordReset)).all()) == 1


def test_complete_checks_the_link_before_the_password(db, mailbox):
    with pytest.raises(Invalid, match="not valid"):
        password_reset.complete(db, "wrong", "x", "y")
