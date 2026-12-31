"""The public, read-only demo."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import func, select

from sentinel.db.models import Project, ProjectMember
from sentinel.db.session import session_scope
from sentinel.errors import AppError
from sentinel.services import brain, demo, sample


@pytest.fixture
def demo_web(settings: Any, make_user: Any, make_project: Any) -> Iterator[Any]:
    """The application in demo mode, with a visitor who can see one project."""
    from fastapi.testclient import TestClient

    from sentinel.web.app import create_app

    settings(SENTINEL_DEMO_MODE="true")
    make_project(make_user("admin"), "Shown in the demo")
    with session_scope() as db:
        demo.ensure_visitor(db)
        demo.share_all(db)
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        yield client


def test_visitors_are_signed_in_as_the_viewer(demo_web):
    reply = demo_web.get("/", follow_redirects=False)
    assert reply.status_code == 303 and reply.headers["location"] == "/demo"
    reply = demo_web.get("/demo", follow_redirects=False)
    assert reply.status_code == 303 and reply.headers["location"] == "/"
    page = demo_web.get("/")
    assert page.status_code == 200
    assert "Public demo." in page.text
    assert demo.VISITOR_NAME in page.text


def test_the_visitor_is_only_a_viewer(demo_web):
    with session_scope() as db:
        guest = demo.visitor(db)
        assert guest is not None and guest.role == "viewer"
        shared = db.scalar(select(func.count()).where(ProjectMember.user_id == guest.id))
        assert shared == db.scalar(select(func.count()).select_from(Project))


def test_sign_in_pages_lead_to_the_demo(demo_web):
    for path in ("/login", "/signup", "/forgot-password"):
        reply = demo_web.get(path, follow_redirects=False)
        assert reply.headers["location"] == "/demo", path


def test_demo_refuses_every_change(demo_web):
    demo_web.get("/demo")
    reply = demo_web.post(
        "/projects",
        data={"name": "Mine"},
        headers={"referer": "http://testserver/runs?page=2"},
        follow_redirects=False,
    )
    assert reply.status_code == 303 and reply.headers["location"] == "/runs?page=2"
    assert "public demo" in demo_web.get("/").text
    with session_scope() as db:
        assert db.scalar(select(Project.id).where(Project.name == "Mine")) is None


def test_demo_refuses_api_and_agent_changes(demo_web):
    for path in ("/api/v1/evaluate", "/mcp"):
        reply = demo_web.post(path, json={})
        assert reply.status_code == 403, path
        assert "public demo" in reply.json()["error"]


def test_a_crafted_referer_cannot_redirect_elsewhere(demo_web):
    demo_web.get("/demo")
    for referer in ("http://testserver//evil.example/x", "javascript:alert(1)"):
        reply = demo_web.post("/projects", headers={"referer": referer}, follow_redirects=False)
        assert reply.headers["location"] == "/", referer


def test_signing_out_still_works(demo_web):
    import re

    demo_web.get("/demo")
    csrf = re.search(r'name="csrf" value="([^"]+)"', demo_web.get("/").text).group(1)
    reply = demo_web.post("/logout", data={"csrf": csrf}, follow_redirects=False)
    assert reply.status_code == 303


def test_no_demo_entrance_outside_demo_mode(web):
    assert web.client.get("/demo", follow_redirects=False).status_code == 404
    reply = web.client.get("/", follow_redirects=False)
    assert reply.headers["location"] == "/login"


def test_demo_entrance_explains_a_missing_setup(settings):
    from fastapi.testclient import TestClient

    from sentinel.web.app import create_app

    settings(SENTINEL_DEMO_MODE="true")
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        reply = client.get("/demo")
    assert reply.status_code == 400
    assert "demo-setup" in reply.text


def test_prepare_says_when_the_models_are_missing(monkeypatch):
    monkeypatch.setattr(demo, "installed_status", lambda: {"embedder": False})
    with pytest.raises(AppError, match="download-models"):
        demo.prepare()


@pytest.mark.models
def test_prepare_builds_the_demo_once():
    assert demo.prepare() == {"sample": True, "example_company": True}
    assert demo.prepare() == {"sample": False, "example_company": False}
    with session_scope() as db:
        names = set(db.scalars(select(Project.name)))
        assert {sample.PROJECT, brain.EXAMPLE} <= names
        guest = demo.visitor(db)
        shared = db.scalar(select(func.count()).where(ProjectMember.user_id == guest.id))
        assert shared == len(names)


@pytest.mark.models
def test_demo_setup_command(monkeypatch, capsys):
    from sentinel.__main__ import main

    monkeypatch.setattr(sys, "argv", ["sentinel", "demo-setup"])
    main()
    assert "Demo prepared" in capsys.readouterr().out
    main()
    assert "already prepared" in capsys.readouterr().out


def test_export_saves_a_working_static_copy(settings, make_user, make_project, tmp_path):
    from sentinel.services import static_demo

    settings(SENTINEL_DEMO_MODE="true")
    make_project(make_user("admin"), "Shown in the demo")
    with session_scope() as db:
        demo.ensure_visitor(db)
        demo.share_all(db)
    done = static_demo.export(tmp_path / "site", "/sentinel-ai/")
    site = tmp_path / "site"
    assert done["pages"] >= 10
    home = (site / "index.html").read_text()
    assert 'href="/sentinel-ai/runs/"' in home
    assert 'src="/sentinel-ai/static/app.js"' in home
    assert "static-note" in home and "Public demo." in home
    assert (site / "runs" / "index.html").exists() and (site / "static" / "app.css").exists()
    assert (site / ".nojekyll").exists() and (site / "404.html").exists()
    for page in site.rglob("*.html"):
        text = page.read_text()
        assert 'href="/login' not in text and 'href="/runs' not in text, page


def test_export_needs_demo_mode(tmp_path):
    from sentinel.services import static_demo

    with pytest.raises(RuntimeError, match="DEMO_MODE"):
        static_demo.export(tmp_path / "site")


def test_static_file_names():
    from sentinel.services.static_demo import _file_for, _key

    assert _file_for(_key("/", "")) == "index.html"
    assert _file_for(_key("/runs", "")) == "runs/index.html"
    assert _file_for(_key("/runs", "b=2&a=1")) == _file_for(_key("/runs", "a=1&b=2"))
    assert _file_for(_key("/runs/3/report.pdf", "")) == "runs/3/report.pdf"
