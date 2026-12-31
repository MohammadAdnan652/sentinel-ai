"""Request dependencies: database session, signed-in user, CSRF, flash messages, rendering."""

from __future__ import annotations

import base64
import json
import secrets
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import AfterValidator
from sqlalchemy.orm import Session as Db

from sentinel import __version__
from sentinel.config import get_settings
from sentinel.db.models import Role, User
from sentinel.db.session import session_scope
from sentinel.engine.evaluator import METRICS
from sentinel.engine.stakes import DOMAINS, LIMITATION
from sentinel.errors import Forbidden
from sentinel.security import can, find_session
from sentinel.services import runs, safeguard
from sentinel.services.stats import model_key, verdict
from sentinel.web import charts
from sentinel.web.icons import LOGO, icon

COOKIE, FLASH = "sentinel_session", "sentinel_flash"
HERE = Path(__file__).parent


# The limit keeps the offset within what SQLite can hold.
Page = Annotated[int, AfterValidator(lambda p: min(max(p, 1), 1_000_000))]


class LoginRequired(Exception):
    pass


def get_db() -> Iterator[Db]:
    with session_scope() as db:
        yield db


# "function" scope commits before the response is sent, so a redirect always sees the change.
DbDep = Annotated[Db, Depends(get_db, scope="function")]


def current_user(request: Request, db: DbDep) -> User:
    session = find_session(db, request.cookies.get(COOKIE, ""))
    if session is None:
        raise LoginRequired
    request.state.user = session.user
    request.state.csrf = session.csrf_token
    return session.user


UserDep = Annotated[User, Depends(current_user)]


def check_csrf(request: Request, user: UserDep, csrf: Annotated[str, Form()] = "") -> User:
    if not secrets.compare_digest(csrf.encode(), request.state.csrf.encode()):
        raise Forbidden("This form has expired. Go back, reload the page and try again.")
    return user


# Use on every state-changing page route.
FormUser = Annotated[User, Depends(check_csrf)]


# --- Rendering ----------------------------------------------------------------------------

templates = Jinja2Templates(directory=HERE / "templates")

_LABELS = {
    "no_verdict": "No verdict",
    "needs_review": "Needs review",
    "single": "Evaluation",
    "reevaluate": "Re-evaluate",
    "reevaluation": "Re-evaluation",
    "rag": "RAG",
    "connections": "Connection test",
    "api": "API",
    "pattern": "Rule",
    "model": "Semantic model",
    "judge": "LLM judge",
}


def label(value: object) -> str:
    text = str(value)
    return _LABELS.get(text, text.replace("_", " ").replace(".", ": ").capitalize())


def number(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def seconds(ms: float | None) -> str:
    return "n/a" if ms is None else f"{ms / 1000:.1f} s"


def usd(value: float | None) -> str:
    return "n/a" if value is None else f"${value:.4f}"


def when(value: datetime | None) -> str:
    return value.strftime("%d %b %Y, %H:%M UTC") if value else "n/a"


def size(value: int) -> str:
    return f"{value / 1_000_000:.1f} MB" if value >= 1_000_000 else f"{max(1, value // 1000)} KB"


def initials(name: str) -> str:
    words = name.split()
    return "".join(w[0] for w in (words[:1] + words[-1:] if len(words) > 1 else words)).upper()


def query(values: dict[str, Any], **changes: Any) -> str:
    """A query string that keeps the current filters. Empty values are left out."""
    merged = values | changes
    return urlencode({k: v for k, v in merged.items() if v not in ("", None)})


env = templates.env
env.filters.update(
    label=label,
    number=number,
    percent=percent,
    seconds=seconds,
    usd=usd,
    when=when,
    size=size,
    initials=initials,
    query=query,
)
env.globals.update(
    charts=charts,
    icon=icon,
    logo=LOGO,
    METRICS=METRICS,
    Role=Role,
    can=can,
    model_key=model_key,
    verdict=verdict,
    waiting_for_review=safeguard.waiting,
    started_by=runs.started_by,
    topics=safeguard.topics,
    safety_status=safeguard.safety_status,
    review_state=safeguard.review_state,
    SAFETY=safeguard.SAFETY,
    DOMAINS=DOMAINS,
    LIMITATION=LIMITATION,
    version=__version__,
    demo_mode=lambda: get_settings().demo_mode,
)
env.trim_blocks = True
env.lstrip_blocks = True


def render(request: Request, name: str, /, status_code: int = 200, **context: Any) -> HTMLResponse:
    context.setdefault("user", getattr(request.state, "user", None))
    context["csrf"] = getattr(request.state, "csrf", "")
    context["flash"] = _read_flash(request)
    response = templates.TemplateResponse(request, name, context, status_code=status_code)
    if context["flash"]:
        response.delete_cookie(FLASH)
    return response


def _read_flash(request: Request) -> dict[str, str] | None:
    try:
        value = json.loads(base64.urlsafe_b64decode(request.cookies.get(FLASH, "")))
        return {"kind": "bad" if value["kind"] == "bad" else "good", "text": str(value["text"])}
    except (ValueError, KeyError, TypeError):
        return None


def redirect(url: str, message: str = "", *, kind: str = "good") -> Response:
    response = RedirectResponse(url, status_code=303)
    if message:
        value = json.dumps({"kind": kind, "text": message[:600]}).encode()
        response.set_cookie(
            FLASH,
            base64.urlsafe_b64encode(value).decode(),
            max_age=60,
            httponly=True,
            samesite="lax",
            secure=get_settings().secure_cookies,
        )
    return response
