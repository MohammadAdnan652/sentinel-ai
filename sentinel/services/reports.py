"""CSV and PDF reports for one evaluation run."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape  # nosec B406 - escaping text, not parsing XML

from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from sentinel import __version__
from sentinel.db.models import Result, Run, utcnow
from sentinel.engine.evaluator import METRICS
from sentinel.engine.risk import redact
from sentinel.engine.stakes import LIMITATION
from sentinel.services import safeguard
from sentinel.services.stats import model_key, model_rows, run_summary, verdict

VERDICTS = {
    "passed": "Pass",
    "failed": "Fail",
    "needs_review": "Needs review",
    "no_verdict": "No verdict",
    "error": "Error",
    "pending": "Pending",
}
SAMPLE_NOTICE = (
    "Synthetic data. The company, policies, questions and answers in this report are fictional "
    "and were written for demonstration. Reviews by the scripted demo reviewer were not made by a "
    "person. This is not a client engagement."
)
LIMITATIONS = [
    LIMITATION,
    "High-stakes topics (health, law, money) are found automatically and can be missed.",
    "Scores measure agreement with the supplied sources and reference answers. They do not prove "
    "that a statement is true.",
    "Groundedness, faithfulness, completeness and context coverage use a small language inference "
    "model, unless a run names an LLM judge. It misses some paraphrases and arithmetic, and it can "
    "flag correct statements.",
    "Contradiction detection favours precision. A contradiction may be reported as unsupported.",
    "Risk flags are warnings until a reviewer confirms them. Toxicity, bias and harmful advice are "
    "not covered by the built-in checks.",
    "Results from a small sample do not predict behaviour on other questions.",
]


def filename(run: Run, suffix: str) -> str:
    safe = "".join(c if c.isascii() and c.isalnum() else "-" for c in run.name.lower())
    slug = "-".join(part for part in safe.split("-") if part)[:60] or "run"
    return f"sentinel-{slug}-{run.id[:8]}.{suffix}"


def _safe_cell(value: Any) -> Any:
    """Stop spreadsheet programs from running text that looks like a formula."""
    if isinstance(value, str) and value.lstrip()[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return "" if value is None else value


def run_csv(run: Run) -> bytes:
    """One row per result. Encoded with a BOM so that Excel reads it as UTF-8."""
    metrics = run.config["metrics"]
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(
        ["run_id", "run_name", "run_created_utc", "synthetic_data", "evaluator", "pass_mark",
         "result_id", "case", "model", "verdict", "quality_score", "retrieval_score",
         "risk_level", "flags", "review_status", "latency_ms", "input_tokens", "output_tokens",
         "cost_usd", *metrics, "prompt", "response", "verdict_reasons", "error",
         "safety_assessment", "high_stakes", "review_required", "review_note"]
    )  # fmt: skip
    for r in run.results:
        scores = {m.metric: m.score if m.status == "scored" else m.status for m in r.metrics}
        row = [
            run.id, run.name, run.created_at.isoformat(), run.is_sample, run.config["evaluator"],
            run.config["threshold"], r.id, r.case_name, model_key(r), VERDICTS[verdict(r)],
            r.quality_score, r.retrieval_score, r.risk_level,
            "; ".join(f"{f.severity} {f.category} ({f.verification})" for f in r.flags),
            r.review_status, r.latency_ms, r.input_tokens, r.output_tokens, r.cost_usd,
            *[scores.get(m, "") for m in metrics],
            redact(r.prompt), redact(r.response), " ".join(r.verdict_reasons), r.error,
            safeguard.SAFETY[safeguard.safety_status(r)], safeguard.topics(r), safeguard.waiting(r),
            safeguard.review_state(r),
        ]  # fmt: skip
        writer.writerow([_safe_cell(v) for v in row])
    return buffer.getvalue().encode("utf-8-sig")


# --- PDF ----------------------------------------------------------------------------------

INK, MUTED = colors.HexColor("#191919"), colors.HexColor("#5f6368")
LINE = colors.HexColor("#dfe1e5")
ACCENT, WASH = colors.HexColor("#1b64be"), colors.HexColor("#f4f6f9")
GOOD, BAD, WARN = (
    colors.HexColor("#006c10"),
    colors.HexColor("#b3261e"),
    colors.HexColor("#8a5a00"),
)
VERDICT_COLOR = {"passed": GOOD, "needs_review": WARN, "failed": BAD, "error": BAD}
FONT, BOLD = "Vera", "VeraBd"


def _register_fonts() -> None:
    # Bundled with ReportLab. Unlike the standard PDF fonts, these are embedded in the file.
    if FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONT, "Vera.ttf"))
        pdfmetrics.registerFont(TTFont(BOLD, "VeraBd.ttf"))
        pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=BOLD, italic=FONT, boldItalic=BOLD)


def _style(name: str, **kwargs: Any) -> ParagraphStyle:
    base: dict[str, Any] = {"fontName": FONT, "fontSize": 8.5, "leading": 12, "textColor": INK}
    return ParagraphStyle(name, **{**base, **kwargs})


S = {
    "title": _style("title", fontName=BOLD, fontSize=19, leading=24, spaceAfter=3),
    "sub": _style("sub", textColor=MUTED, leading=13),
    "h2": _style("h2", fontName=BOLD, fontSize=12, leading=16, spaceBefore=13, spaceAfter=5),
    "h3": _style("h3", fontName=BOLD, fontSize=9.5, leading=13),
    "body": _style("body"),
    "small": _style("small", fontSize=7.5, leading=10, textColor=MUTED),
    "cell": _style("cell", fontSize=7.5, leading=10),
    "head": _style("head", fontName=BOLD, fontSize=7.5, leading=10, textColor=MUTED),
    "kpi": _style("kpi", fontName=BOLD, fontSize=16, leading=20),
    "notice": _style("notice", fontSize=8, leading=11, textColor=WARN),
}


def _supported(text: str) -> str:
    """The embedded font covers Western European text. Say so instead of drawing empty boxes."""
    swaps = {"→": "->", "≥": ">=", "≤": "<=", "−": "-", "✓": "Yes", "✗": "No", "₹": "INR "}
    for old, new in swaps.items():
        text = text.replace(old, new)
    font: Any = pdfmetrics.getFont(FONT)  # a TTFont, see _register_fonts
    glyphs = font.face.charToGlyph
    return "".join(c if ord(c) in glyphs or c in "\n\t" else "?" for c in text)


def _p(text: object, style: str = "body", limit: int | None = None) -> Paragraph:
    value = str(text)
    if limit and len(value) > limit:
        value = value[:limit].rsplit(" ", 1)[0] + " […]"
    return Paragraph(escape(_supported(value)).replace("\n", "<br/>"), S[style])


def _score(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _table(rows: list[list[Any]], widths: list[float], *, header: bool = True) -> Table:
    cells = [
        [
            c if isinstance(c, Flowable) else _p(c, "head" if header and i == 0 else "cell")
            for c in row
        ]
        for i, row in enumerate(rows)
    ]
    table = Table(cells, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    style: list[Any] = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), WASH))
    table.setStyle(TableStyle(style))
    return table


def _bar(value: float) -> Drawing:
    width, height = 48 * mm, 7
    drawing = Drawing(width, height + 2)
    for length, color in ((width, WASH), (width * value, ACCENT)):
        look: dict[str, Any] = {"fillColor": color, "strokeColor": None}
        drawing.add(Rect(0, 1, length, height, **look))
    return drawing


def _verdict_cell(result: Result) -> Paragraph:
    key = verdict(result)
    color = VERDICT_COLOR.get(key, MUTED)
    style = ParagraphStyle("v", parent=S["cell"], fontName=BOLD, textColor=color)
    return Paragraph(VERDICTS[key], style)


def _when(value: datetime | None) -> str:
    return value.strftime("%d %B %Y, %H:%M UTC") if value else "Not finished"


def _notice(text: str) -> list[Flowable]:
    box = Table([[_p(text, "notice")]], colWidths=[174 * mm])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff6e0")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e6c980")),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))  # fmt: skip
    return [Spacer(1, 8), box]


def _summary_text(run: Run, s: dict[str, Any]) -> str:
    parts = [f"This run evaluated {s['total']} response{'s' if s['total'] != 1 else ''}."]
    if s["judged"]:
        parts.append(f"{s['passed']} of {s['judged']} that received a verdict passed.")
    if s["needs_review"]:
        parts.append(
            f"{s['needs_review']} reached the pass mark but must be checked by a person first."
        )
    if s["no_verdict"]:
        parts.append(f"{s['no_verdict']} could not be given a verdict.")
    if s["errors"]:
        parts.append(f"{s['errors']} could not be evaluated because of an error.")
    if high := s["flags"]["high"]:
        parts.append(f"{high} high severity risk flag{'s were' if high != 1 else ' was'} raised.")
    reviewed = s["total"] - s["reviews"]["unreviewed"]
    by = "The scripted demo reviewer has" if run.is_sample else "People have"
    parts.append(f"{by} reviewed {reviewed} of {s['total']}.")
    return " ".join(parts)


def run_pdf(run: Run, *, author: str = "", prepared_for: str = "") -> bytes:
    _register_fonts()
    summary = run_summary(run)
    story: list[Flowable] = [
        _p("AI evaluation report", "sub"),
        _p(run.name, "title"),
        _p(f"Project: {run.project.name}", "sub"),
        _p(f"Run created {_when(run.created_at)}. Finished {_when(run.finished_at)}.", "sub"),
    ]
    if author:
        story.append(_p(f"Prepared by {author}", "sub"))
    if prepared_for:
        story.append(_p(f"Prepared for {prepared_for}", "sub"))
    if run.is_sample:
        story += _notice(SAMPLE_NOTICE)
    if summary["held"]:
        text = f"{summary['held']} of {summary['total']} responses must be checked by a person."
        story += _notice(f"{text} {LIMITATION if summary['high_stakes'] else ''}".strip())
    elif summary["high_stakes"]:
        story += _notice(LIMITATION)

    pass_rate = summary["passed"] / summary["judged"] if summary["judged"] else None
    tiles = [
        ("Responses", str(summary["total"])),
        ("Pass rate", _percent(pass_rate)),
        ("Average quality", _score(summary["quality"])),
        ("High risk flags", str(summary["flags"]["high"])),
    ]
    kpis = Table(
        [[_p(v, "kpi") for _, v in tiles], [_p(k, "small") for k, _ in tiles]],
        colWidths=[43.5 * mm] * 4,
    )
    kpis.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), WASH), ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
    ]))  # fmt: skip
    story += [_p("Summary", "h2"), kpis, Spacer(1, 7), _p(_summary_text(run, summary))]

    story += _metric_section(run)
    if len(rows := model_rows(run.results)) > 1:
        head = ["Response set", "Results", "Pass rate", "Quality", "Avg latency", "Cost", "Errors"]
        body = [
            [r["model"], r["results"], _percent(r["pass_rate"]), _score(r["quality"]),
             "n/a" if r["latency_ms"] is None else f"{r['latency_ms'] / 1000:.1f} s",
             "n/a" if r["cost_usd"] is None else f"${r['cost_usd']:.4f}", r["errors"]]
            for r in rows
        ]  # fmt: skip
        story += [_p("Comparison", "h2"), _table([head, *body], [58, 18, 20, 18, 22, 20, 18])]

    head = ["#", "Test case", "Response set", "Verdict", "Quality", "Risk", "Review"]
    body = [
        [i, r.case_name or r.prompt[:80], model_key(r), _verdict_cell(r), _score(r.quality_score),
         r.risk_level.capitalize(), r.review_status.capitalize()]
        for i, r in enumerate(run.results, 1)
    ]  # fmt: skip
    story += [_p("Results", "h2"), _table([head, *body], [8, 62, 38, 18, 15, 15, 18])]
    story.append(_p("Findings", "h2"))
    notable = [
        r for r in run.results if verdict(r) != "passed" or r.flags or r.reviews or r.high_stakes
    ]
    if not notable:
        story.append(_p("Every response passed, with no risk flags."))
    for r in notable:
        story += _finding(run.results.index(r) + 1, r)
    story += _configuration(run)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=17 * mm,
        bottomMargin=18 * mm, title=f"AI evaluation report: {run.name}",
        author=author or "SENTINEL AI", creator=f"SENTINEL AI {__version__}",
    )  # fmt: skip
    label = "Synthetic demonstration data" if run.is_sample else "SENTINEL AI"

    def footer(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setFont(FONT, 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, f"{label}  |  Run {run.id[:8]}  |  {_when(utcnow())}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _metric_section(run: Run) -> list[Flowable]:
    rows: list[list[Any]] = [["Metric", "Average", "", "Scored", "Method"]]
    for key in run.config["metrics"]:
        found = [m for r in run.results for m in r.metrics if m.metric == key]
        scores = [m.score for m in found if m.score is not None]
        average = sum(scores) / len(scores) if scores else None
        methods = sorted({m.method.split(" (")[0] for m in found if m.score is not None})
        label = METRICS[key].label + (" *" if METRICS[key].group == "retrieval" else "")
        rows.append(
            [label, _score(average), _bar(average) if average is not None else "Not applicable",
             f"{len(scores)} of {len(found)}", ", ".join(methods) or "-"]
        )  # fmt: skip
    note = (
        "* Retrieval metrics score the passages that were found, not the answer. They are left "
        "out of the quality score, as are the safety indicators, which act as a separate gate."
    )
    table = _table(rows, [40, 16, 52, 20, 46])
    return [_p("Metrics", "h2"), table, Spacer(1, 3), _p(note, "small")]


def _finding(number: int, r: Result) -> list[Flowable]:
    top: list[Flowable] = [
        Spacer(1, 6),
        _p(f"{number}. {r.case_name or 'Result'} - {VERDICTS[verdict(r)]}", "h3"),
        _p(f"Response set: {model_key(r)}. Quality {_score(r.quality_score)}.", "small"),
        Spacer(1, 2),
        _p(f"Question: {redact(r.prompt)}", "body", 500),
        _p(f"Response: {redact(r.response)}" if r.response else f"Error: {r.error}", "body", 900),
    ]
    out: list[Flowable] = [KeepTogether(top)]
    if r.verdict_reasons:
        why = "Why the score passed: " if r.passed and (r.high_stakes or r.held) else "Why: "
        out.append(_p(why + " ".join(r.verdict_reasons)))
    if r.high_stakes or r.held:
        status = safeguard.SAFETY[safeguard.safety_status(r)]
        topic = safeguard.topics(r) or "none"
        out.append(
            _p(f"Safety assessment: {status}. High-stakes topic: {topic}. "
               f"Human review: {safeguard.review_state(r)}")
        )  # fmt: skip
    if r.flags:
        rows: list[list[Any]] = [["Severity", "Found by", "Warning and evidence", "Reviewer"]]
        basis = {"pattern": "Rule", "model": "Semantic model", "judge": "LLM judge"}
        for f in r.flags:
            text = f"{f.summary}\n{f.evidence}" if f.evidence else f.summary
            rows.append(
                [f.severity.capitalize(), basis[f.basis], _p(text, "cell", 600),
                 f.verification.capitalize()]
            )  # fmt: skip
        out += [Spacer(1, 3), _table(rows, [18, 26, 108, 22])]
    for review in r.reviews:
        own = " (reviewed their own run)" if review.self_review else ""
        who = f"Review by {review.reviewer.name}{own}, {_when(review.created_at)}"
        said = " Says they are qualified in this field (not checked)." if review.specialist else ""
        text = f"{who}: {review.decision}. {review.comment}{said}"
        out += [Spacer(1, 2), _p(text, "body", 800)]
    return out


def _configuration(run: Run) -> list[Flowable]:
    c = run.config
    judge = c["evaluator"]
    models = c["local_models"]
    rows: list[list[Any]] = [
        ["Evaluator", "Local models and rules" if judge == "local" else f"LLM judge: {judge}"],
        ["Pass mark", f"{c['threshold']:.2f}. Every answer metric must also reach 0.50, "
         "with no high severity flag."],
        ["Sample size", f"{len(run.results)} responses"],
        ["Weights", ", ".join(
            f"{METRICS[m].label} {w:g}" for m, w in c["weights"].items()
            if METRICS[m].group == "answer")],
        ["Embedding model", models["embedder"]],
        ["Relevance model", models["relevance"]],
        ["Inference model", models["nli"]],
        ["Run ID", run.id],
        ["Software", f"SENTINEL AI {__version__}"],
    ]  # fmt: skip
    out: list[Flowable] = [
        KeepTogether([_p("Configuration", "h2"), _table(rows, [36, 138], header=False)]),
    ]
    limits: list[Flowable] = [_p("Limitations", "h2")]
    for item in LIMITATIONS:
        limits += [_p(f"•  {item}"), Spacer(1, 2)]
    return [*out, KeepTogether(limits)]
