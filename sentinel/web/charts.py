"""Small server-rendered SVG charts. Tooltips are added by app.js from `data-tip`."""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlencode

from markupsafe import Markup, escape

PASS_MARK, FLOOR = 0.7, 0.5


def _svg(width: int, height: int, label: str, body: str) -> Markup:
    return Markup(  # nosec B704 - every dynamic value below is a number or passed to escape()
        f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(label)}">{body}</svg>'
    )


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def trend(points: list[dict[str, Any]], unit: str) -> Markup:
    """Average quality score over time, as one line from 0 to 1."""
    width, height, left, right, top, bottom = 640, 248, 38, 22, 22, 32
    inner_w, inner_h = width - left - right, height - top - bottom
    out = []
    for tick in (0, 0.25, 0.5, 0.75, 1):
        y = top + inner_h * (1 - tick)
        out.append(f'<line class="grid" x1="{left}" x2="{width - right}" y1="{y}" y2="{y}"/>')
        out.append(
            f'<text class="tick" x="{left - 10}" y="{y + 4}" text-anchor="end">{tick:.2f}</text>'
        )
    count = len(points)
    pad = 28 if count > 1 else 0  # keeps the first and last value labels off the axis
    span = inner_w - 2 * pad
    xs = [left + pad + (span * i / (count - 1) if count > 1 else span / 2) for i in range(count)]
    ys = [top + inner_h * (1 - p["value"]) for p in points]
    if count > 1:
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys, strict=True))
        base = top + inner_h
        out.append(
            f'<polygon class="area" points="{xs[0]:.1f},{base} {path} {xs[-1]:.1f},{base}"/>'
        )
        out.append(f'<polyline class="line" points="{path}"/>')
    step = span / max(count - 1, 1)
    every = max(1, count // 6)
    for i, (p, x, y) in enumerate(zip(points, xs, ys, strict=True)):
        tip = f"{p['label']}: {p['value']:.2f} from {p['n']} result{'s' if p['n'] != 1 else ''}"
        start = max(left, x - step / 2)
        hit = min(width - right, x + step / 2) - start
        out.append(
            f'<g class="hit" data-tip="{escape(tip)}">'
            f'<rect x="{start:.1f}" y="{top}" width="{hit:.1f}" height="{inner_h}"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5"/></g>'
        )
        if i in (0, count - 1) or count <= 6:
            out.append(
                f'<text class="value" x="{x:.1f}" y="{y - 11:.1f}" text-anchor="middle">'
                f"{p['value']:.2f}</text>"
            )
        ends = i in (0, count - 1)
        if unit == "day" and (ends or (i % every == 0 and count - 1 - i >= every)):
            name = p["label"]
        elif unit == "run" and count <= 3:
            name = _short(p["label"], 30)
        elif unit == "run" and ends:
            name = "Latest run" if i else "Oldest run"
        else:
            continue
        # Long names at the edges grow inwards, so that they stay inside the chart.
        anchor, at = "middle", x
        if count > 1 and i == 0:
            anchor, at = "start", left
        elif count > 1 and i == count - 1:
            anchor, at = "end", width - right
        out.append(
            f'<text class="tick" x="{at:.1f}" y="{height - 8}" text-anchor="{anchor}">'
            f"{escape(name)}</text>"
        )
    return _svg(width, height, f"Average quality score by {unit}", "".join(out))


def grade(value: float) -> str:
    """Colour band of a score. The number is always shown as well."""
    return "good" if value >= PASS_MARK else "warn" if value >= FLOOR else "bad"


def meter(
    value: float | None, tip: str = "", *, kind: str = "", largest: float | None = None
) -> Markup:
    """One bar, from 0 to 1 or to `largest`. `kind` sets the colour; scores pick their own."""
    if value is None:
        return Markup('<span class="muted">n/a</span>')
    share = value / largest if largest else value
    width = max(0.0, min(1.0, share)) * 100
    kind = kind or grade(value)
    said = f"{value:.2f} out of 1" if largest is None else f"{value:g}"
    return Markup(  # nosec B704
        f'<svg class="meter {escape(kind)}" viewBox="0 0 100 8" preserveAspectRatio="none" '
        f'role="img" aria-label="{said}" data-tip="{escape(tip)}">'
        f'<rect class="track" width="100" height="8"/>'
        f'<rect class="fill" width="{width:.1f}" height="8"/></svg>'
    )


LEVELS = (("high", "High"), ("medium", "Medium"), ("low", "Low"), ("none", "None"))
OUTCOMES = (
    ("passed", "Passed"),
    ("needs_review", "Needs review"),
    ("failed", "Failed"),
    ("no_verdict", "No verdict"),
    ("error", "Error"),
)


def split(counts: dict[str, int], parts: tuple[tuple[str, str], ...] = LEVELS) -> Markup:
    """One bar divided by category. Always shown next to a labelled legend."""
    total = sum(counts.get(key, 0) for key, _ in parts)
    if not total:
        return Markup("")
    out, x = [], 0.0
    for key, name in parts:
        if count := counts.get(key, 0):
            width = count / total * 100
            tip = f"{name}: {count} of {total}"
            out.append(
                f'<rect class="part-{escape(key)}" x="{x:.2f}" width="{max(width - 0.4, 0.4):.2f}" '
                f'height="10" data-tip="{escape(tip)}"/>'
            )
            x += width
    return Markup(  # nosec B704
        f'<svg class="split" viewBox="0 0 100 10" preserveAspectRatio="none" role="img" '
        f'aria-label="Distribution">{"".join(out)}</svg>'
    )


def donut(counts: dict[str, int], label: str) -> Markup:
    """Share of each risk level, with the total in the middle. Shown next to a legend."""
    total = sum(counts.get(key, 0) for key, _ in LEVELS)
    length = 2 * 3.14159 * 40
    out, start = ['<circle cx="50" cy="50" r="40"/>'], 0.0
    used = [(key, name, counts[key]) for key, name in LEVELS if counts.get(key)]
    for key, name, count in used:
        arc = count / total * length
        gap = 1.2 if len(used) > 1 else 0  # a thin gap keeps neighbours apart
        tip = f"{name}: {count} of {total}"
        out.append(
            f'<circle class="part-{key}" cx="50" cy="50" r="40" data-tip="{escape(tip)}" '
            f'stroke-dasharray="{max(arc - gap, 0.4):.2f} {length:.2f}" '
            f'stroke-dashoffset="{-start:.2f}" transform="rotate(-90 50 50)"/>'
        )
        start += arc
    return Markup(  # nosec B704
        f'<svg class="donut" viewBox="0 0 100 100" role="img" aria-label="{escape(label)}">'
        f'{"".join(out)}<text class="value" x="50" y="51" text-anchor="middle">{total}</text>'
        f'<text class="tick" x="50" y="65" text-anchor="middle">responses</text></svg>'
    )


def columns(rows: list[tuple[str, float | None]], label: str, *, percent: bool = False) -> Markup:
    """One column per response set, from 0 to 1. Colours follow the set, not its rank."""
    width, height, left, top, bottom = 640, 270, 38, 26, 34
    inner_h, inner_w = height - top - bottom, width - left - 8
    out = []
    for tick in (0, 0.25, 0.5, 0.75, 1):
        y = top + inner_h * (1 - tick)
        out.append(f'<line class="grid" x1="{left}" x2="{width - 8}" y1="{y}" y2="{y}"/>')
        out.append(
            f'<text class="tick" x="{left - 10}" y="{y + 4}" text-anchor="end">'
            f"{_shown(tick, percent)}</text>"
        )
    step = inner_w / max(len(rows), 1)
    wide = min(96.0, step * 0.5)
    for i, (name, value) in enumerate(rows):
        middle = left + step * (i + 0.5)
        tall = inner_h * (value or 0)
        shown = _shown(value, percent)
        out.append(
            f'<g data-tip="{escape(name)}: {shown}"><rect class="set-{i % 4 + 1}" '
            f'x="{middle - wide / 2:.1f}" y="{top + inner_h - tall:.1f}" width="{wide:.1f}" '
            f'height="{tall:.1f}" rx="4"/><text class="value" x="{middle:.1f}" '
            f'y="{top + inner_h - tall - 9:.1f}" text-anchor="middle">{shown}</text></g>'
        )
        out.append(
            f'<text class="tick" x="{middle:.1f}" y="{height - 9}" text-anchor="middle">'
            f"{escape(_short(name, int(step / 7.5)))}</text>"
        )
    return _svg(width, height, label, "".join(out))


def _shown(value: float | None, percent: bool) -> str:
    if value is None:
        return "n/a"
    return f"{value:.0%}" if percent else f"{value:.2f}"


def ring(value: float | None, label: str) -> Markup:
    """A score from 0 to 1 as a ring with the number in the middle."""
    length = 2 * 3.14159 * 42
    arc, text, kind = 0.0, "n/a", "none"
    if value is not None:
        arc, text, kind = length * max(0.0, min(1.0, value)), f"{value:.2f}", grade(value)
    return Markup(  # nosec B704
        f'<svg class="ring {kind}" viewBox="0 0 100 100" role="img" '
        f'aria-label="{escape(label)}: {text}"><circle class="track" cx="50" cy="50" r="42"/>'
        f'<circle class="fill" cx="50" cy="50" r="42" stroke-dasharray="{arc:.1f} {length:.1f}" '
        f'transform="rotate(-90 50 50)"/><text x="50" y="50" text-anchor="middle" '
        f'dominant-baseline="central">{text}</text></svg>'
    )


def brain_map(name: str, links: list[tuple[Any, int]], old: set[str], project: str) -> Markup:
    """The connections around one thing: direct ones on an inner ring, the next step outside."""
    from sentinel.engine.connections import key

    width, height, cx, cy = 760, 470, 380, 235
    centre = key(name)
    inner: dict[str, str] = {}
    outer: dict[str, tuple[str, str]] = {}  # key: (name, key of the inner node it hangs on)
    edges: list[tuple[str, str, str, bool]] = []
    for fact, hop in links:
        a, b = (key(fact.subject), fact.subject), (key(fact.object), fact.object)
        near, far = (a, b) if a[0] == centre or (hop > 1 and a[0] in inner) else (b, a)
        if hop == 1 and len(inner) < 8:
            inner.setdefault(*far)
        elif hop == 2 and far[0] not in inner and near[0] in inner and len(outer) < 10:
            outer.setdefault(far[0], (far[1], near[0]))
        edges.append((a[0], b[0], fact.relation, hop == 1))
    at = {centre: (float(cx), float(cy))}
    angles = {}
    for i, k in enumerate(inner):
        angles[k] = 2 * math.pi * i / len(inner) - math.pi / 2
        at[k] = (cx + 175 * math.cos(angles[k]), cy + 110 * math.sin(angles[k]))
    # Outer nodes share the outer ring evenly, in the order of the inner nodes they hang on.
    order = sorted(outer, key=lambda k: angles[outer[k][1]])
    for i, k in enumerate(order):
        angle = 2 * math.pi * i / len(order) + (angles[outer[order[0]][1]] if order else 0)
        at[k] = (cx + 315 * math.cos(angle), cy + 205 * math.sin(angle))
    out, drawn = [], set[tuple[str, str]]()
    for start, end, relation, direct in edges:
        if start not in at or end not in at or (start, end) in drawn:
            continue
        drawn.add((start, end))
        (x1, y1), (x2, y2) = at[start], at[end]
        out.append(
            f'<g data-tip="{escape(relation)}"><line class="link{" near" if direct else ""}" '
            f'x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/></g>'
        )
    names = {centre: name} | inner | {k: v[0] for k, v in outer.items()}
    for k, (x, y) in at.items():
        shown = _short(names[k], 20)
        half = 5 + 3.9 * len(shown)
        kind = "focus" if k == centre else "old" if k in old else ""
        url = "/brain?" + urlencode({"project": project, "entity": names[k]})
        tip = names[k] + (". Replaced by something newer" if k in old else "")
        out.append(
            f'<a class="node {kind}" href="{escape(url)}" data-tip="{escape(tip)}">'
            f'<rect x="{x - half:.1f}" y="{y - 14:.1f}" width="{2 * half:.1f}" height="28" '
            'rx="14"/>'
            f'<text x="{x:.1f}" y="{y + 4.5:.1f}" text-anchor="middle">{escape(shown)}</text></a>'
        )
    chart = _svg(width, height, f"Connections around {name}", "".join(out))
    return Markup(str(chart).replace('role="img"', 'role="group"', 1))  # nosec B704 - as above
