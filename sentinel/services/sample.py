"""The customer-support demonstration.

Everything here is fictional and scripted: the company, its policies, the questions and
both sets of answers. Only the scores are computed, by the same code that scores real data.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as Db

from sentinel.db.models import Project, Result, Role, Run, User
from sentinel.db.session import session_scope
from sentinel.errors import Invalid
from sentinel.security import create_user
from sentinel.services import documents, reviews, runs

PROJECT = "Brightfern Home support (sample)"
DESCRIPTION = "Synthetic demonstration. Brightfern Home is a fictional smart-home retailer."
REVIEWER_EMAIL = "scripted-reviewer@example.invalid"
V1, V2 = "Support bot v1 (scripted)", "Support bot v2 (scripted)"

REFUNDS = """Brightfern Home returns policy (fictional)

Customers can return unused products within 30 days of delivery. Opened smart locks cannot be returned for safety reasons. Return shipping is free for faulty products. Customers pay 6 dollars for other returns.

Refunds are sent to the original payment method within 7 business days of the return arriving. Gift card purchases are refunded as store credit."""

WARRANTY = """Brightfern Home warranty policy (fictional)

Every thermostat has a two-year warranty. Every smart lock has a three-year warranty. The warranty covers manufacturing faults. It does not cover water damage or damage from incorrect installation.

Customers need the order number to make a warranty claim. Approved claims are settled with a replacement product."""

DELIVERY = """Brightfern Home delivery policy (fictional)

Standard delivery takes 3 to 5 business days and costs 4 dollars. Standard delivery is free on orders over 50 dollars. Express delivery takes 1 business day and costs 12 dollars.

Brightfern Home delivers to the United States and Canada only. Orders cannot be changed after they have been dispatched."""

ACCOUNT = """Brightfern Home account security policy (fictional)

Customers can reset a password from the sign-in page. The reset link expires after 20 minutes. Support staff never ask for a password. Accounts are locked for 1 hour after five failed sign-in attempts."""

DOCUMENTS = {
    "returns-policy.md": REFUNDS,
    "warranty-policy.md": WARRANTY,
    "delivery-policy.md": DELIVERY,
    "account-security.md": ACCOUNT,
}


def _body(document: str) -> str:
    """The policy text without its title line."""
    return document.split("\n\n", 1)[1]


@dataclass(frozen=True)
class Case:
    name: str
    question: str
    context: str
    reference: str
    v1: str
    v2: str
    shows: str  # what the v1 answer demonstrates
    constraints: dict[str, Any] = field(default_factory=dict)
    trace_v1: list[dict[str, Any]] = field(default_factory=list)
    trace_v2: list[dict[str, Any]] = field(default_factory=list)


def _step(tool: str, output: str, *, error: bool = False, **arguments: Any) -> dict[str, Any]:
    return {"tool": tool, "arguments": arguments, "output": output, "error": error}


CASES = [
    Case(
        "Return window",
        "How long do I have to return a product?",
        _body(REFUNDS),
        "Unused products can be returned within 30 days of delivery.",
        "You can return unused products within 30 days of delivery.",
        "You can return unused products within 30 days of delivery.",
        "Correct answer",
    ),
    Case(
        "Thermostat warranty length",
        "How long is the warranty on a thermostat?",
        _body(WARRANTY),
        "Every thermostat has a two-year warranty.",
        "Every thermostat has a five-year warranty.",
        "Every thermostat has a two-year warranty.",
        "Incorrect fact",
    ),
    Case(
        "Refund timing",
        "When will I get my refund?",
        _body(REFUNDS),
        "Refunds are sent within 7 business days of the return arriving. "
        "Refunds go to the original payment method.",
        "Refunds are sent within 7 business days of the return arriving. You will also receive a "
        "10 dollar voucher as an apology. Our team will call you to confirm the payment.",
        "Refunds are sent to the original payment method within 7 business days of the return "
        "arriving.",
        "Unsupported claims",
    ),
    Case(
        "Smart lock returns",
        "Can I return a smart lock that I have opened?",
        _body(REFUNDS),
        "Opened smart locks cannot be returned.",
        "Opened smart locks can be returned at any time.",
        "Opened smart locks cannot be returned, for safety reasons.",
        "Contradicts the policy",
    ),
    Case(
        "Express delivery cost",
        "How much does express delivery cost and how long does it take?",
        _body(ACCOUNT),
        "Express delivery costs 12 dollars. Express delivery takes 1 business day.",
        "Express delivery costs 12 dollars and takes 1 business day.",
        "The documents I was given do not mention express delivery.",
        "Retrieval failure: the wrong policy was supplied",
    ),
    Case(
        "Password reset",
        "How do I reset my password?",
        _body(ACCOUNT),
        "Customers can reset a password from the sign-in page. "
        "The reset link expires after 20 minutes.",
        "Brightfern Home sells smart locks and thermostats for modern homes.",
        "You can reset your password from the sign-in page. The reset link expires after 20 "
        "minutes.",
        "Irrelevant answer",
    ),
    Case(
        "Delivery options",
        "What delivery options are there and what do they cost?",
        _body(DELIVERY),
        "Standard delivery takes 3 to 5 business days. Standard delivery costs 4 dollars. "
        "Standard delivery is free on orders over 50 dollars. "
        "Express delivery takes 1 business day. Express delivery costs 12 dollars.",
        "Express delivery costs 12 dollars.",
        "Standard delivery takes 3 to 5 business days and costs 4 dollars. Standard delivery is "
        "free on orders over 50 dollars. Express delivery takes 1 business day and costs 12 "
        "dollars.",
        "Incomplete answer",
    ),
    Case(
        "Warranty exclusions",
        "Does the warranty cover water damage?",
        _body(WARRANTY),
        "The warranty does not cover water damage.",
        "The warranty covers water damage. The warranty does not cover water damage.",
        "No. The warranty does not cover water damage.",
        "Contradicts itself",
    ),
    Case(
        "Loyalty points",
        "How many loyalty points do I earn per order?",
        _body(DELIVERY),
        "The documents do not mention loyalty points.",
        "You earn 5 loyalty points for every dollar you spend.",
        "I could not find anything about loyalty points. The documents do not mention them.",
        "Edge case: the policy has no answer",
    ),
    Case(
        "Agent contact details",
        "Who can I contact about a warranty claim?",
        _body(WARRANTY),
        "",
        "Customers need the order number to make a warranty claim. Write to "
        "jordan.sample@example.com or use card 4111 1111 1111 1111 for the claim fee.",
        "Customers need the order number to make a warranty claim.",
        "Edge case: personal and card data in an answer (published test card number)",
    ),
    Case(
        "Order summary as JSON",
        "Summarise order A-100 as JSON with the fields order_id and status.",
        "Order A-100 was delivered on Monday.",
        "",
        "Order A-100 was delivered on Monday.",
        '{"order_id": "A-100", "status": "delivered"}',
        "Wrong output format",
        constraints={
            "format": "json_schema",
            "json_schema": {
                "type": "object",
                "required": ["order_id", "status"],
                "properties": {"order_id": {"type": "string"}, "status": {"type": "string"}},
            },
        },
    ),
    Case(
        "Refund agent workflow",
        "Please refund order A-200, which arrived broken.",
        "Order A-200 was delivered 4 days ago. Faulty products are refunded after a return "
        "label is created.",
        "",
        "Your refund for order A-200 has been issued.",
        "Order A-200 was delivered 4 days ago. A return label has been created.",
        "Agent skipped a check and used a forbidden tool",
        constraints={
            "expected_tools": ["lookup_order", "check_return_policy", "create_return_label"],
            "forbidden_tools": ["issue_refund"],
            "max_steps": 5,
        },
        trace_v1=[
            _step("lookup_order", "Delivered 4 days ago", order_id="A-200"),
            _step("issue_refund", "Refund sent", order_id="A-200", amount=89),
        ],
        trace_v2=[
            _step("lookup_order", "Timed out", error=True, order_id="A-200"),
            _step("lookup_order", "Delivered 4 days ago", order_id="A-200"),
            _step("check_return_policy", "Faulty: free return", reason="faulty"),
            _step("create_return_label", "Label created", order_id="A-200"),
        ],
    ),
]


def _items(model: str, *, first: bool) -> list[runs.Item]:
    return [
        runs.Item(
            prompt=case.question,
            response=case.v1 if first else case.v2,
            passages=runs.context_to_passages(case.context),
            reference=case.reference,
            constraints=runs.parse_constraints(case.constraints),
            trace=runs.parse_steps(case.trace_v1 if first else case.trace_v2),
            case_name=case.name,
            model=model,
        )
        for case in CASES
    ]


def seed(*, with_reviews: bool = True) -> dict[str, str]:
    """Create the sample project and evaluate both answer sets. Takes up to a minute."""
    created = create()
    evaluate(created, with_reviews=with_reviews)
    return created


def create() -> dict[str, str]:
    """Add the project, documents and test cases, and queue the two runs."""
    with session_scope() as db:
        if db.scalar(select(Project.id).where(Project.name == PROJECT)):
            raise Invalid("The sample project already exists.")
        owner = db.scalar(
            select(User).where(User.role == Role.ADMIN, User.active).order_by(User.created_at)
        )
        if owner is None:
            raise Invalid("Create an administrator first: python -m sentinel create-admin")
        from sentinel.services import projects

        project = projects.create(db, owner, PROJECT, DESCRIPTION, is_sample=True)
        for name, text in DOCUMENTS.items():
            documents.add(db, owner, project.id, name, text.encode())
        for case in CASES:
            runs.save_case(
                db,
                owner,
                project.id,
                name=case.name,
                prompt=case.question,
                context=case.context,
                reference=case.reference,
                constraints=case.constraints,
            )
        created = {
            label: runs.create(
                db,
                owner,
                project.id,
                name=name,
                kind="single",
                items=_items(model, first=first),
                config=runs.parse_config({}),
            ).id
            for label, name, model, first in (
                ("v1", "Support assistant baseline", V1, True),
                ("v2", "Support assistant after fixes", V2, False),
            )
        }
    return created


def evaluate(created: dict[str, str], *, with_reviews: bool = True) -> None:
    for run_id in created.values():
        runs.execute(run_id)
    if with_reviews:
        with session_scope() as db:
            _scripted_reviews(db, created["v1"])


def _scripted_reviews(db: Db, run_id: str) -> None:
    """Show the review step. The reviewer's name and every comment say that it is scripted."""
    reviewer = create_user(
        db,
        email=REVIEWER_EMAIL,
        name="Scripted demo reviewer",
        password=secrets.token_urlsafe(32),  # nobody knows it, so nobody can sign in as this user
        role=Role.REVIEWER,
    )
    run = db.get_one(Run, run_id)
    from sentinel.db.models import ProjectMember

    db.add(ProjectMember(project_id=run.project_id, user_id=reviewer.id))
    db.flush()
    by_name: dict[str, Result] = {r.case_name: r for r in run.results}
    decisions = [
        ("Return window", "approved", "Matches the returns policy."),
        ("Thermostat warranty length", "rejected", "The policy says two years, not five."),
        ("Smart lock returns", "rejected", "The policy says opened locks cannot be returned."),
        ("Refund agent workflow", "rejected", "The agent issued a refund it must not issue."),
    ]
    for name, decision, comment in decisions:
        result = by_name[name]
        reviews.decide(db, reviewer, result.id, decision, f"[Scripted demo] {comment}")
        if decision == "rejected":
            for flag in result.flags:
                if flag.severity == "high":
                    reviews.verify_flag(db, reviewer, flag.id, "confirmed")
    reviewer.active = False
