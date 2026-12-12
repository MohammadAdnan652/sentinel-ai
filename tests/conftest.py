"""Shared fixtures. Every test gets its own database; nothing touches `data/` or the network."""

from __future__ import annotations

import json
import os
import re
import shutil
import socketserver
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from email import message_from_string
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

PREFIXES = ("SENTINEL_", "OPENAI_", "ANTHROPIC_", "COMPAT_")
MODEL_DIR = os.environ.get("SENTINEL_MODEL_DIR")
PASSWORD = "correct horse battery"
SITE = "https://sentinel.example.invalid"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    from sentinel.engine.local_models import installed_status

    if not all(installed_status().values()):
        skip = pytest.mark.skip(reason="local models are not installed")
        for item in items:
            if "models" in item.keywords or "browser" in item.keywords:
                item.add_marker(skip)


def _reset() -> None:
    from sentinel.config import get_settings
    from sentinel.db.session import reset_caches
    from sentinel.security import limiter

    reset_caches()
    get_settings.cache_clear()
    limiter.clear()


@pytest.fixture(scope="session")
def blank_database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A migrated, empty database, copied for each test instead of migrating every time."""
    from sentinel.config import Settings
    from sentinel.db.session import upgrade_database

    Settings.model_config["env_file"] = None  # a developer's .env must not affect tests
    folder = tmp_path_factory.mktemp("blank")
    os.environ["SENTINEL_DATA_DIR"] = str(folder)
    _reset()
    upgrade_database()
    _reset()
    del os.environ["SENTINEL_DATA_DIR"]
    return folder / "sentinel.db"


@pytest.fixture(autouse=True)
def settings(
    blank_database: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., None]]:
    """Fresh settings and database. Call the fixture to change a setting in the test."""
    for key in list(os.environ):
        if key.startswith(PREFIXES):
            monkeypatch.delenv(key)
    if MODEL_DIR:
        monkeypatch.setenv("SENTINEL_MODEL_DIR", MODEL_DIR)
    monkeypatch.setenv("SENTINEL_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SENTINEL_ALLOWED_HOSTS", "testserver,127.0.0.1")
    (tmp_path / "data").mkdir()
    shutil.copy(blank_database, tmp_path / "data" / "sentinel.db")
    _reset()

    def change(**values: str) -> None:
        from sentinel.config import get_settings

        for name, value in values.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()

    yield change
    _reset()


@pytest.fixture
def db(settings: Any) -> Iterator[Any]:
    from sentinel.db.session import session_scope

    with session_scope() as session:
        yield session


@pytest.fixture
def make_user(settings: Any) -> Callable[..., Any]:
    def make(role: str = "admin", name: str = "") -> Any:
        from sentinel.db.session import session_scope
        from sentinel.security import create_user

        name = name or role
        with session_scope() as session:
            return create_user(
                session, email=f"{name}@example.invalid", name=name, password=PASSWORD, role=role
            )

    return make


@pytest.fixture
def make_project() -> Callable[..., str]:
    def make(user: Any, name: str = "Project", members: list[Any] | None = None) -> str:
        from sentinel.db.models import ProjectMember
        from sentinel.db.session import session_scope
        from sentinel.services import projects

        with session_scope() as session:
            project = projects.create(session, user, name)
            for member in members or []:
                session.add(ProjectMember(project_id=project.id, user_id=member.id))
            return project.id

    return make


class Browser:
    """A signed-in client that sends the CSRF token a real page would hold."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self.csrf = ""

    def sign_in(self, user: Any, password: str = PASSWORD) -> Any:
        self.client.cookies.clear()
        reply = self.client.post("/login", data={"email": user.email, "password": password})
        page = self.client.get("/settings").text
        found = re.search(r'name="csrf" value="([^"]+)"', page)
        self.csrf = found.group(1) if found else ""
        return reply

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.client.get(url, **kwargs)

    def post(self, url: str, data: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        return self.client.post(url, data={"csrf": self.csrf, **(data or {})}, **kwargs)


@pytest.fixture
def web(settings: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Browser]:
    """The real application. Background runs finish before the request returns."""
    from fastapi.testclient import TestClient

    from sentinel.services import runs
    from sentinel.web.app import create_app

    monkeypatch.setattr(runs, "submit", runs.execute)
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        yield Browser(client)


@dataclass
class FakeServer:
    """A local HTTP server that plays back replies in a provider's wire format."""

    url: str = ""
    replies: list[tuple[int, Any]] = field(default_factory=list)
    requests: list[dict[str, Any]] = field(default_factory=list)
    headers: list[dict[str, str]] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    delay: float = 0


@pytest.fixture
def provider_server() -> Iterator[FakeServer]:
    fake = FakeServer()
    release = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            fake.requests.append(json.loads(body))
            fake.headers.append({k.lower(): v for k, v in self.headers.items()})
            fake.paths.append(self.path)
            if fake.delay:
                release.wait(fake.delay)
            status, reply = fake.replies.pop(0) if len(fake.replies) > 1 else fake.replies[0]
            data = json.dumps(reply).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                pass  # the client gave up, which the timeout test expects

        def log_message(self, *_: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fake.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield fake
    release.set()
    server.shutdown()
    server.server_close()


def openai_reply(text: str | None = "Hello.", finish: str = "stop") -> dict[str, Any]:
    return {
        "id": "x",
        "object": "chat.completion",
        "created": 1,
        "model": "test-model-2026",
        "choices": [
            {"index": 0, "finish_reason": finish, "message": {"role": "assistant", "content": text}}
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
    }


def anthropic_reply(text: str = "Hello.", stop: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-test",
        "content": [{"type": "text", "text": text}] if text else [],
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 5},
    }


@pytest.fixture
def compatible(settings: Callable[..., None], provider_server: FakeServer) -> FakeServer:
    """Configure the OpenAI-compatible provider to talk to the local server."""
    provider_server.replies = [(200, openai_reply())]
    settings(
        COMPAT_BASE_URL=provider_server.url + "/v1",
        COMPAT_MODELS="small,large",
        COMPAT_API_KEY="test-secret-value",
        SENTINEL_PROVIDER_MAX_RETRIES="0",
    )
    return provider_server


class Mailbox(socketserver.ThreadingTCPServer):
    """Enough SMTP to receive messages. It offers no encryption."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Smtp)
        self.messages = []
        self.refuse = False


class _Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        self.say("220 ready")
        for raw in self.rfile:
            command = raw.decode().strip()
            verb = command.split(" ")[0].upper()
            if verb == "DATA":
                self.say("354 go on")
                lines = []
                while (line := self.rfile.readline().decode()) != ".\r\n":
                    lines.append(line.replace("\r\n", "\n"))
                self.server.messages.append(message_from_string("".join(lines)))
                self.say("250 stored")
            elif verb == "RCPT" and self.server.refuse:
                self.say(f"550 no such person {command}")
            elif verb == "QUIT":
                self.say("221 bye")
                return
            else:
                self.say("250 ok")

    def say(self, text):
        self.wfile.write(f"{text}\r\n".encode())


@pytest.fixture
def mailbox(settings):
    with Mailbox() as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        settings(
            SENTINEL_PUBLIC_URL=SITE,
            SENTINEL_SMTP_HOST="127.0.0.1",
            SENTINEL_SMTP_PORT=str(server.server_address[1]),
            SENTINEL_SMTP_SECURITY="none",
            SENTINEL_SMTP_FROM="SENTINEL AI <no-reply@example.invalid>",
            SENTINEL_RATE_LIMIT_LOGIN="100",
        )
        yield server
        server.shutdown()


def link_token(message):
    text = message.get_payload(decode=True).decode()
    token = re.search(r"/reset-password\?token=(\S+)$", text, re.M).group(1)
    assert len(token) == 43  # 256 random bits
    return token
