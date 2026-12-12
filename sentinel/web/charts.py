"""Small server-rendered SVG charts. Tooltips are added by app.js from `data-tip`."""

from __future__ import annotations

from typing import Any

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
