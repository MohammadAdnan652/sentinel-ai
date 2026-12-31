"""The public, read-only demo.

`prepare` builds the demo once: an owner account nobody can sign in to, the sample
customer-support project, the example company and a viewer account for visitors.
With `SENTINEL_DEMO_MODE=true`, every visitor is signed in as that viewer and the
app refuses any change, so one visitor cannot alter what the next one sees.
"""

from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session as Db

from sentinel.db.models import Project, ProjectMember, Role, User
from sentinel.db.session import session_scope, upgrade_database
from sentinel.engine.local_models import installed_status
from sentinel.errors import AppError
from sentinel.security import create_user

OWNER_EMAIL = "owner@demo.invalid"
VISITOR_EMAIL = "visitor@demo.invalid"
VISITOR_NAME = "Demo visitor"

# Requests that change nothing. Everything else is refused in demo mode.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Signing out is allowed, so the sign-out button does not end on an error page.
ALLOWED_POSTS = frozenset({"/logout"})
READ_ONLY = (
    "This is the public demo, so nothing can be changed. "
    "Run SENTINEL AI on your own computer to evaluate your own answers."
)


def visitor(db: Db) -> User | None:
    return db.scalar(select(User).where(User.email == VISITOR_EMAIL, User.active))


def blocks(method: str, path: str) -> bool:
    """True when demo mode must refuse this request."""
    return method not in SAFE_METHODS and path not in ALLOWED_POSTS


def prepare() -> dict[str, bool]:
    """Create whatever part of the demo is missing. Safe to run on every start."""
    from sentinel.services import brain, sample

    # Documents are embedded when they are added, so nothing works without the models.
    if not all(installed_status().values()):
        raise AppError("The demo needs the local models. Run: python -m sentinel download-models")
    upgrade_database()
    done = {"sample": False, "example_company": False}
    with session_scope() as db:
        owner = db.scalar(select(User).where(User.email == OWNER_EMAIL))
        if owner is None:
            # A random password that is never shown: nobody can sign in as the owner.
            owner = create_user(
                db,
                email=OWNER_EMAIL,
                name="Demo owner",
                password=secrets.token_urlsafe(32),
                role=Role.ADMIN,
            )
        ensure_visitor(db)
        if db.scalar(select(Project.id).where(Project.name == brain.EXAMPLE)) is None:
            brain.add_example(db, owner)
            done["example_company"] = True

    with session_scope() as db:
        has_sample = db.scalar(select(Project.id).where(Project.name == sample.PROJECT))
    if has_sample is None:
        sample.evaluate(sample.create())
        done["sample"] = True

    with session_scope() as db:
        share_all(db)
    return done


def ensure_visitor(db: Db) -> User:
    """The viewer account that every visitor shares. Created when missing."""
    guest = db.scalar(select(User).where(User.email == VISITOR_EMAIL))
    if guest is None:
        guest = create_user(
            db,
            email=VISITOR_EMAIL,
            name=VISITOR_NAME,
            password=secrets.token_urlsafe(32),
            role=Role.VIEWER,
        )
    return guest


def share_all(db: Db) -> None:
    """Give the visitor read access to every project in the demo."""
    guest = visitor(db)
    if guest is None:
        return
    shared = set(
        db.scalars(select(ProjectMember.project_id).where(ProjectMember.user_id == guest.id))
    )
    for project_id in db.scalars(select(Project.id)):
        if project_id not in shared:
            db.add(ProjectMember(project_id=project_id, user_id=guest.id))
