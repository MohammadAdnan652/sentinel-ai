"""ASGI middleware: body limits, security headers and request logging."""

from __future__ import annotations

import logging
import time
import uuid
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("sentinel.http")

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; "
    "base-uri 'none'"
)


class _TooLarge(Exception):
    pass


class GuardMiddleware:
    def __init__(self, app: ASGIApp, *, max_body: int, https: bool) -> None:
        self.app = app
        self.max_body = max_body
        self.https = https

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        request_id = uuid.uuid4().hex[:12]
        scope.setdefault("state", {})["request_id"] = request_id
        started, status, sent, received = time.perf_counter(), 500, False, 0

        async def guarded_send(message: Message) -> None:
            nonlocal status, sent
            if message["type"] == "http.response.start":
                sent, status = True, message["status"]
                self._add_headers(MutableHeaders(scope=message), scope["path"], request_id)
            await send(message)

        async def guarded_receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_body:
                raise _TooLarge
            return message

        try:
            length = headers.get("content-length", "0")
            if not length.isdecimal() or int(length) > self.max_body:
                raise _TooLarge
            if scope["method"] not in ("GET", "HEAD", "OPTIONS") and not _same_origin(headers):
                response = PlainTextResponse("This request came from another site.", 403)
                await response(scope, receive, guarded_send)
            else:
                await self.app(scope, guarded_receive, guarded_send)
        except _TooLarge:
            if sent:
                raise
            response = PlainTextResponse("The request is too large.", 413)
            await response(scope, receive, guarded_send)
        finally:
            # The path only. Query strings can hold search text.
            if not scope["path"].startswith("/static/"):
                logger.info(
                    "request",
                    extra={
                        "request_id": request_id,
                        "method": scope["method"],
                        "path": scope["path"],
                        "status": status,
                        "ms": round((time.perf_counter() - started) * 1000),
                    },
                )

    def _add_headers(self, headers: MutableHeaders, path: str, request_id: str) -> None:
        headers["Content-Security-Policy"] = CSP
        headers["X-Content-Type-Options"] = "nosniff"
        headers["Referrer-Policy"] = "same-origin"
        headers["Cross-Origin-Opener-Policy"] = "same-origin"
        headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        headers["X-Request-ID"] = request_id
        headers["Cache-Control"] = "no-cache" if path.startswith("/static/") else "no-store"
        if self.https:
            headers["Strict-Transport-Security"] = "max-age=31536000"


def _same_origin(headers: Headers) -> bool:
    """Browsers send Origin on every cross-site POST. Scripts using API tokens send none."""
    origin = headers.get("origin")
    return origin is None or urlsplit(origin).netloc == headers.get("host")


class DemoGuard:
    """Demo mode: refuse every change, and send sign-in pages to the demo entrance."""

    _ENTRANCES = frozenset({"/login", "/signup", "/forgot-password"})

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        from starlette.responses import JSONResponse, RedirectResponse

        from sentinel.services import demo

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method, path = scope["method"], scope["path"]
        if method in demo.SAFE_METHODS and path in self._ENTRANCES:
            await RedirectResponse("/demo", status_code=303)(scope, receive, send)
        elif demo.blocks(method, path):
            if path.startswith(("/api/", "/mcp")):
                response: Response = JSONResponse({"error": demo.READ_ONLY}, status_code=403)
            else:
                response = _back_with_notice(scope, demo.READ_ONLY)
            await response(scope, receive, send)
        else:
            await self.app(scope, receive, send)


def _back_with_notice(scope: Scope, message: str) -> Response:
    """Return to the page the form was on, with the read-only notice shown as a message."""
    from sentinel.web.deps import redirect

    referer = Headers(scope=scope).get("referer", "")
    parts = urlsplit(referer)
    back = parts.path or "/"
    if parts.query:
        back += f"?{parts.query}"
    if not back.startswith("/") or back.startswith("//"):
        back = "/"
    return redirect(back, message, kind="bad")
