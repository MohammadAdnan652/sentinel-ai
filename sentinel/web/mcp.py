"""MCP endpoint, so other AI agents can use a project's knowledge while they work.

It is the same data and the same access rules as the JSON API: a personal API token decides which
projects an agent sees. The tools only read. The official SDK handles the protocol.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.orm import Session as Db
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from sentinel import __version__
from sentinel.config import get_settings
from sentinel.db.models import User
from sentinel.db.session import session_scope
from sentinel.engine import local_models as lm
from sentinel.engine.text import claims
from sentinel.errors import AppError
from sentinel.providers.registry import available_targets
from sentinel.security import find_api_user, limiter
from sentinel.services import brain, documents, projects
from sentinel.web.api import answer_json, connections_json

INSTRUCTIONS = (
    "Knowledge about a company: its documents, and the connections between people, decisions and "
    "projects that they state. Call list_projects first. Name the document when you use a fact. "
    "Do not present anything marked outdated as current."
)


def _token(header: str) -> str:
    scheme, _, token = header.partition(" ")
    return token if scheme.lower() == "bearer" else ""


@contextmanager
def _caller(ctx: Context[Any, Any]) -> Iterator[tuple[Db, User]]:
    """The person whose token the agent sent. Errors that are safe to show reach the agent."""
    try:
        with session_scope() as db:
            user = find_api_user(db, _token((ctx.headers or {}).get("authorization", "")))
            if user is None:
                raise ToolError("Send a valid API token.")
            limiter.hit(f"evaluate:{user.id}", get_settings().rate_limit_evaluate)
            yield db, user
    except (AppError, lm.ModelUnavailable) as exc:
        raise ToolError(str(exc)) from exc


def build() -> MCPServer[Any]:
    server: MCPServer[Any] = MCPServer(
        "sentinel-ai", title="SENTINEL AI", version=__version__, instructions=INSTRUCTIONS
    )

    @server.tool()
    def list_projects(ctx: Context[Any, Any]) -> dict[str, Any]:
        """List the projects you can read and the models that ask_company can use."""
        with _caller(ctx) as (db, user):
            return {
                "projects": [{"id": p.id, "name": p.name} for p in projects.visible(db, user)],
                "models": [f"{p}/{m}" for p, _, m in available_targets()],
            }

    @server.tool()
    def search_documents(
        project_id: str, question: str, ctx: Context[Any, Any]
    ) -> list[dict[str, Any]]:
        """Find the passages in a project's documents that are closest in meaning to a question."""
        with _caller(ctx) as (db, user):
            found = documents.search(db, user, project_id, question)
            return [{"document": p.filename, "page": p.page, "text": p.text} for p in found]

    @server.tool()
    def get_connections(
        project_id: str, about: str, ctx: Context[Any, Any], hops: int = 2
    ) -> list[dict[str, Any]]:
        """See what a person, decision, project or product is connected to, with source quotes.

        `hops` is how many steps to follow, from 1 to 3.
        """
        with _caller(ctx) as (db, user):
            return connections_json(brain.facts(db, user, project_id), about, hops)

    @server.tool()
    def ask_company(
        project_id: str, question: str, model: str, ctx: Context[Any, Any]
    ) -> dict[str, Any]:
        """Get a short answer with numbered sources. Every sentence is checked against them.

        `model` is one of the models from list_projects.
        """
        with _caller(ctx) as (db, user):
            db.commit()
        try:
            return answer_json(brain.ask(user, project_id, question, model))
        except (AppError, lm.ModelUnavailable) as exc:
            raise ToolError(str(exc)) from exc

    @server.tool()
    def check_statement(
        project_id: str, statement: str, ctx: Context[Any, Any]
    ) -> list[dict[str, Any]]:
        """Before you state something about the company, check whether its documents support it."""
        from sentinel.engine.evidence import check_claims

        with _caller(ctx) as (db, user):
            passages = documents.search(db, user, project_id, statement)
        if not (found := claims(statement)[:20]):
            raise ToolError("Write a full sentence that states something.")
        try:
            checks = check_claims(found, [p.text for p in passages])
        except lm.ModelUnavailable as exc:
            raise ToolError(str(exc)) from exc
        return [
            {
                "statement": c.claim,
                "verdict": c.verdict,
                "source": c.source,
                "document": passages[c.passage].filename,
                "note": c.note,
            }
            for c in checks
        ]

    return server


class AgentDoor:
    """The ASGI app behind /mcp. It turns away callers without a valid token."""

    def __init__(self) -> None:
        self._server = build()
        self._app = self._server.streamable_http_app(
            stateless_http=True,
            json_response=True,
            # Host and Origin are already checked for every route (see app.py and middleware.py).
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        async with self._server.session_manager.run():
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        token = _token(Headers(scope=scope).get("authorization", ""))
        if not token or not await run_in_threadpool(_known, token):
            refused = JSONResponse(
                {"error": "Send a valid API token as: Authorization: Bearer <token>"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await refused(scope, receive, send)
            return
        await self._app(scope, receive, send)


def _known(token: str) -> bool:
    with session_scope() as db:
        return find_api_user(db, token) is not None
