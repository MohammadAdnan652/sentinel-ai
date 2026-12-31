"""Application factory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import Route

from sentinel import __version__
from sentinel.config import get_settings
from sentinel.db.session import session_scope, upgrade_database
from sentinel.engine.local_models import ModelUnavailable, installed_status
from sentinel.errors import AppError
from sentinel.logs import configure_logging
from sentinel.services import runs
from sentinel.web.deps import HERE, LoginRequired, render
from sentinel.web.middleware import DemoGuard, GuardMiddleware

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    upgrade_database()
    with session_scope() as db:
        if closed := runs.fail_interrupted(db):
            logger.warning("interrupted_runs_closed", extra={"count": closed})
    logger.info("started", extra={"version": __version__, "local_models": installed_status()})
    async with app.state.mcp.running():
        yield
    runs.shutdown()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    app = FastAPI(
        title="SENTINEL AI API",
        version=__version__,
        description="Evaluate LLM, RAG and agent output. Authenticate with a personal API token.",
        lifespan=lifespan,
        docs_url=None,  # the bundled docs page loads scripts from a CDN, which the CSP blocks
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    if settings.demo_mode:
        app.add_middleware(DemoGuard)
    app.add_middleware(
        GuardMiddleware,
        max_body=(settings.max_upload_mb + 1) * 1_000_000,
        https=settings.secure_cookies,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.hosts)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    from sentinel.web import api, pages
    from sentinel.web.mcp import AgentDoor

    app.include_router(api.router)
    app.include_router(pages.router)
    app.state.mcp = AgentDoor()
    app.router.routes.append(Route("/mcp", app.state.mcp, methods=["GET", "POST", "DELETE"]))

    @app.get("/demo", include_in_schema=False)
    def demo_entry() -> Response:
        """Sign the visitor in as the demo viewer. Exists only in demo mode."""
        if not get_settings().demo_mode:
            raise HTTPException(404)
        from sentinel.services import demo
        from sentinel.web.deps import redirect
        from sentinel.web.pages import _signed_in

        with session_scope() as db:
            guest = demo.visitor(db)
            if guest is None:
                raise AppError("The demo is not prepared yet. Run: python -m sentinel demo-setup")
            return _signed_in(db, guest, redirect("/"))

    @app.get("/healthz", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def ready() -> Response:
        """Ready means the database answers and the local models are installed."""
        checks: dict[str, Any] = {"local_models": all(installed_status().values())}
        try:
            with session_scope() as db:
                db.execute(text("SELECT 1 FROM users LIMIT 1"))
            checks["database"] = True
        except Exception:
            logger.exception("database_check_failed")
            checks["database"] = False
        ok = all(checks.values())
        return JSONResponse({"ready": ok, **checks}, status_code=200 if ok else 503)

    _add_error_handlers(app)
    return app


def _add_error_handlers(app: FastAPI) -> None:
    def respond(request: Request, status: int, message: str) -> Response:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": message}, status_code=status)
        return render(request, "error.html", status_code=status, status=status, message=message)

    @app.exception_handler(LoginRequired)
    async def login_required(_request: Request, _exc: LoginRequired) -> Response:
        return RedirectResponse("/demo" if get_settings().demo_mode else "/login", status_code=303)

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> Response:
        return respond(request, exc.status, str(exc))

    @app.exception_handler(ModelUnavailable)
    async def no_model(request: Request, exc: ModelUnavailable) -> Response:
        return respond(request, 503, str(exc))

    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, exc: RequestValidationError) -> Response:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"][1:])
        message = str(first["msg"]).removeprefix("Value error, ")
        return respond(request, 422, f"{where}: {message}" if where else message)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> Response:
        message = "This page does not exist." if exc.status_code == 404 else str(exc.detail)
        return respond(request, exc.status_code, message)

    @app.exception_handler(Exception)
    async def crash(request: Request, exc: Exception) -> Response:
        request_id = getattr(request.state, "request_id", "")
        logger.error("unhandled_error", extra={"request_id": request_id}, exc_info=exc)
        return respond(request, 500, f"Something went wrong on the server. Reference: {request_id}")
