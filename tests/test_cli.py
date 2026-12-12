"""Command line."""

import sys

import pytest
from sqlalchemy import select

from sentinel.__main__ import main
from sentinel.db.models import User
from sentinel.db.session import session_scope


def call(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["sentinel", *args])
    main()


def test_create_admin(monkeypatch, capsys):
    monkeypatch.setenv("SENTINEL_ADMIN_PASSWORD", "a long test password")
    call(monkeypatch, "create-admin", "--email", "Me@Example.invalid", "--name", "Me")
    with session_scope() as db:
        assert db.scalar(select(User)).role == "admin"
    assert "a long test password" not in "".join(capsys.readouterr())
    with pytest.raises(SystemExit, match="already exists"):
        call(monkeypatch, "create-admin", "--email", "me@example.invalid", "--name", "Me")


def test_weak_password_is_refused(monkeypatch):
    monkeypatch.setenv("SENTINEL_ADMIN_PASSWORD", "short")
    with pytest.raises(SystemExit, match="at least 12"):
        call(monkeypatch, "create-admin", "--email", "a@example.invalid", "--name", "A")


def test_demo_needs_an_administrator(monkeypatch):
    with pytest.raises(SystemExit, match="Create an administrator"):
        call(monkeypatch, "seed-demo")


def test_server_is_local_only_by_default(monkeypatch):
    import uvicorn

    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda _app, **options: seen.update(options))
    call(monkeypatch, "serve")
    assert seen["host"] == "127.0.0.1" and "reload" not in seen
    assert seen["access_log"] is False  # it would log query strings, which hold search text


def test_reset_password_on_the_server(monkeypatch, capsys, make_user):
    from sentinel.security import authenticate

    user = make_user()
    monkeypatch.setattr("getpass.getpass", lambda _prompt: "seven green kettles")
    call(monkeypatch, "reset-password", "--email", user.email.upper())
    with session_scope() as db:
        assert authenticate(db, user.email, "seven green kettles").id == user.id
    assert "seven green kettles" not in "".join(capsys.readouterr())
    with pytest.raises(SystemExit, match="no account"):
        call(monkeypatch, "reset-password", "--email", "nobody@example.invalid")
