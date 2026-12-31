"""Save the read-only demo as a static website, for free hosting such as GitHub Pages.

The exporter signs in as the demo visitor, follows every link inside the app, and writes each
page as a file. Links are rewritten to those files, so the site works without a server. Forms
cannot work there: a small script shows the read-only notice instead of submitting them.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from collections import deque
from collections.abc import Callable
from functools import partial
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from sentinel.services import demo

# Pages that make no sense without a server, or that only exist to change something.
SKIP = (
    "/demo",
    "/logout",
    "/login",
    "/signup",
    "/forgot-password",
    "/reset-password",
    "/metrics",
    "/healthz",
    "/readyz",
    "/api/",
    "/mcp",
    "/static/",
    "/settings",
)
MAX_PAGES = 600
_LINK = re.compile(r'(?P<attr>\b(?:href|src|action|data-poll)=")(?P<url>[^"]*)(?P<end>")')
_CSS_URL = re.compile(r"url\((?P<q>['\"]?)(?P<url>/[^)'\"]*)(?P=q)\)")

NOTICE = (
    "This is a saved copy of the SENTINEL AI demo, so nothing can be changed here. "
    "Run SENTINEL on your own computer to evaluate your own AI answers."
)
STATIC_SCRIPT = f"""
<script>
document.addEventListener("submit", function (event) {{
  event.preventDefault();
  var note = document.getElementById("static-note");
  if (note) {{ note.hidden = false; clearTimeout(note.timer);
    note.timer = setTimeout(function () {{ note.hidden = true; }}, 6000); }}
}}, true);
</script>
<div id="static-note" class="static-note" role="status" hidden>{escape(NOTICE)}</div>
"""


def _key(path: str, query: str) -> str:
    """A stable, canonical form of an in-app address: the path and its sorted query."""
    pairs = sorted(parse_qsl(query, keep_blank_values=True))
    return path + ("?" + urlencode(pairs) if pairs else "")


def _file_for(key: str) -> str:
    """The file a page is saved as, relative to the site root."""
    path, _, query = key.partition("?")
    parts = path.strip("/")
    if parts and "." in parts.rsplit("/", 1)[-1]:
        name = parts  # a download such as runs/3/report.pdf
        if query:
            stem, dot, ext = name.rpartition(".")
            name = f"{stem}-{_digest(query)}{dot}{ext}"
        return name
    folder = f"{parts}/" if parts else ""
    return folder + (f"q-{_digest(query)}.html" if query else "index.html")


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def _skipped(path: str) -> bool:
    return any(path == s or path.startswith(s if s.endswith("/") else s + "/") for s in SKIP)


def _links(html: str, here: str) -> list[tuple[str, str]]:
    found = []
    for match in _LINK.finditer(html):
        raw = match.group("url").replace("&amp;", "&")
        if match.group("attr").startswith(("action", "data-poll")):
            continue
        parts = urlsplit(urljoin("http://app" + here, raw))
        if parts.netloc == "app" and not _skipped(parts.path):
            found.append((parts.path or "/", parts.query))
    return found


def _swap(match: re.Match[str], *, target: Callable[[str, str], str], here: str) -> str:
    return match.group("attr") + target(match.group("url"), here) + match.group("end")


def export(out: Path, base: str = "/") -> dict[str, int]:
    """Write the demo site to `out`. `base` is where it will be served, such as /sentinel-ai/."""
    from fastapi.testclient import TestClient

    from sentinel.config import get_settings
    from sentinel.web.app import create_app

    if not get_settings().demo_mode:
        raise RuntimeError("Set SENTINEL_DEMO_MODE=true to export the demo.")
    base = "/" + base.strip("/") + "/" if base.strip("/") else "/"
    pages: dict[str, bytes] = {}
    kinds: dict[str, str] = {}
    with TestClient(create_app(), base_url="http://127.0.0.1") as client:
        if client.get("/demo", follow_redirects=False).status_code != 303:
            raise RuntimeError("The demo is not prepared. Run demo-setup first.")
        queue = deque([("/", "")])
        seen = {_key("/", "")}
        while queue and len(pages) < MAX_PAGES:
            path, query = queue.popleft()
            key = _key(path, query)
            reply = client.get(key, follow_redirects=False)
            if reply.status_code != 200:
                continue
            kind = reply.headers.get("content-type", "")
            pages[key], kinds[key] = reply.content, kind
            if kind.startswith("text/html"):
                for link in _links(reply.text, path):
                    if (k := _key(*link)) not in seen:
                        seen.add(k)
                        queue.append(link)

    def target(raw: str, here: str) -> str:
        parts = urlsplit(urljoin("http://app" + here, raw.replace("&amp;", "&")))
        if parts.netloc != "app":
            return raw
        if parts.path.startswith("/static/"):
            return base + parts.path[1:]
        key = _key(parts.path or "/", parts.query)
        if key not in pages:
            key = _key(parts.path or "/", "")
        if key not in pages:
            return base  # a page the copy does not have, such as sign-out
        fragment = f"#{parts.fragment}" if parts.fragment else ""
        name = _file_for(key)
        return (
            base + (name[: -len("index.html")] if name.endswith("index.html") else name) + fragment
        )

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for key, body in pages.items():
        file = out / _file_for(key)
        file.parent.mkdir(parents=True, exist_ok=True)
        if kinds[key].startswith("text/html"):
            here = key.partition("?")[0]
            html = body.decode()
            html = _LINK.sub(partial(_swap, target=target, here=here), html)
            html = html.replace(demo.READ_ONLY, NOTICE)
            html = html.replace("</body>", STATIC_SCRIPT + "</body>", 1)
            file.write_text(html, encoding="utf-8")
        else:
            file.write_bytes(body)

    static = Path(__file__).resolve().parent.parent / "web" / "static"
    shutil.copytree(static, out / "static")
    css = out / "static" / "app.css"
    css.write_text(
        _CSS_URL.sub(
            lambda m: f"url({m.group('q')}{base}{m.group('url')[1:]}{m.group('q')})",
            css.read_text(encoding="utf-8"),
        ),
        encoding="utf-8",
    )
    (out / ".nojekyll").write_text("")
    (out / "404.html").write_bytes((out / "index.html").read_bytes())
    return {"pages": len(pages)}
