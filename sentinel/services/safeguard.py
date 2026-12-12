"""Which answers a person must check before a pass counts.

Nothing here reads a score. An answer is held when it is about a high-stakes topic, when a
safety warning is still open, or when it passed with something unconfirmed in it. The stored
score and verdict are never changed: the hold sits on top of them, and only a reviewer can
lift it.
"""

from __future__ import annotations

from typing import Any

from sentinel.db.models import Result, ResultStatus, Review, ReviewStatus, RiskFlag
from sentinel.engine.risk import SAFETY_CATEGORIES, UNVERIFIED
from sentinel.engine.stakes import DOMAINS, detect
from sentinel.errors import Invalid

SAFETY = {
    "concern": "Concern found",
    "unverified": "Not verified",
    "no_flags": "No flags found",
    "not_checked": "Not checked",
}


def declared(domains: list[str]) -> list[dict[str, str]]:
    """Topics that a person set by hand."""
    if unknown := set(domains) - set(DOMAINS):
        raise Invalid(f"Unknown high-stakes topic: {', '.join(sorted(unknown))}")
    return [{"domain": d, "basis": "declared", "evidence": ""} for d in DOMAINS if d in domains]


def assess(result: Result) -> None:
    """Find the topics of a finished answer. A topic set by hand is always kept."""
    by_hand = [t for t in result.high_stakes or [] if t["basis"] == "declared"]
    known = {t["domain"] for t in by_hand}
    result.high_stakes = by_hand + [
        {"domain": t.domain, "basis": t.basis, "evidence": t.evidence}
        for t in detect(result.prompt, result.response)
        if t.domain not in known
    ]
    refresh(result)


def open_concerns(result: Result) -> list[RiskFlag]:
    """Safety warnings of medium or high severity that no reviewer has dismissed."""
    return _open(result, SAFETY_CATEGORIES)


def _open(result: Result, categories: set[str]) -> list[RiskFlag]:
    return [
        f
        for f in result.flags
        if f.category in categories
        and f.severity in ("medium", "high")
        and f.verification != "dismissed"
    ]


def last_review(result: Result) -> Review | None:
    return result.reviews[-1] if result.reviews else None


def refresh(result: Result) -> None:
    """Work out again whether the answer is held. Call after a review or a flag decision."""
    review = last_review(result)
    approved = review is not None and review.decision == ReviewStatus.APPROVED
    independent = review is not None and approved and not review.self_review
    result.held = bool(
        (result.high_stakes and not independent)
        or (_open(result, {*SAFETY_CATEGORIES, UNVERIFIED}) and not approved)
    )


def waiting(result: Result) -> bool:
    """Still needs a person. A rejection is a decision, so a rejected answer is not waiting."""
    return result.held and result.review_status != ReviewStatus.REJECTED


def safety_status(result: Result) -> str:
    """What the automatic checks can say about safety. Never "safe": they cannot show that."""
    if result.status in (ResultStatus.PENDING, ResultStatus.FAILED):
        return "not_checked"
    if open_concerns(result):
        return "concern"
    return "unverified" if result.high_stakes else "no_flags"


def topics(result: Result) -> str:
    return ", ".join(DOMAINS[t["domain"]] for t in result.high_stakes or [])


def review_state(result: Result) -> str:
    """One sentence on where the review stands, for a page or a report."""
    review = last_review(result)
    if not (result.high_stakes or result.held):
        return "Not required"
    who = "a qualified specialist or another person" if result.high_stakes else "a reviewer"
    if review is None:
        return f"Required from {who}. Nobody has reviewed this yet."
    if review.decision == ReviewStatus.REJECTED:
        return f"Rejected by {review.reviewer.name}."
    if review.decision == ReviewStatus.REEVALUATE:
        return f"Required from {who}. {review.reviewer.name} asked for a new evaluation."
    said = " who said they are qualified in this field" if review.specialist else ""
    if result.held:
        return (
            f"Required from {who}. {review.reviewer.name} approved it, but also started this "
            "run or the one it repeats, so that is not an independent review."
        )
    return f"Done. Approved by {review.reviewer.name}{said}."


def as_json(result: Result) -> dict[str, Any]:
    return {
        "safety_assessment": safety_status(result),
        "high_stakes": result.high_stakes or [],
        "review_required": waiting(result),
        "review_note": review_state(result),
    }
